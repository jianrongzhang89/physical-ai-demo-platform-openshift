"""Materialize a locked context and publish only explicitly requested builds."""
import hashlib
import json
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile
import time
import uuid
import yaml

ROOT = Path(__file__).resolve().parents[1]
TARGETS = ("robotics-base", "hotel-patrol", "sam3-adapter", "sam3-server")
TRANSPORT = ("zenoh-router", "zenoh-bridge")
MAT = ("mat-camera", "mat-viewer", "mat-guard")
WAREHOUSE = ("warehouse-worker", "warehouse-serving", "warehouse-training")
APPS = ROOT / "components/hotel/apps"


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for part in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(part)
    return digest.hexdigest()


def identity(image):
    manifest = json.loads((APPS / "semantic-model-server/model-manifest.json").read_text())
    del manifest["checkpoint"]
    manifest["schema"] = "semantic-deployment/v1"
    manifest["container_digest"] = image.split("@")[1]
    manifest["shared_sha256"] = {
        name: sha(APPS / "semantic-perception" / name)
        for name in ("sam3_backend.py", "inference_contract.py", "sam3_runtime_core.py")
    }
    return manifest


def write_release(output, images):
    output.mkdir(parents=True, exist_ok=True)
    (output / "images.yaml").write_text(yaml.safe_dump(images))
    if "sam3-server" in images:
        image = images["sam3-server"]
        expected = identity(image)
        (output / "serving-identity.json").write_text(json.dumps(expected, indent=2) + "\n")
        (output / "model-serving.yaml").write_text(yaml.safe_dump({
            "image": image, "weightsSha256": expected["weights_sha256"]}))
    for name in ["hotel-patrol", "smoke"]:
        if name in images:
            values = {"image": images[name]}
            if name == "hotel-patrol" and "sam3-adapter" in images:
                values["adapterImage"] = images["sam3-adapter"]
            (output / (name + ".yaml")).write_text(yaml.safe_dump(values))
    for name in ("build.yaml", "inputs.lock.yaml", "bases.lock.yaml"):
        shutil.copyfile(ROOT / "images" / name, output / name)


def execute(cmd, **kwargs):
    return subprocess.check_output(cmd, text=True, **kwargs).strip()


def openshift(name, context, base, project, tag):
    """Use the integrated registry and the build controller's observed output digest."""
    oc = ["oc", "-n", project]
    stream = "physical-ai-" + name
    config = stream + "-" + tag
    if not execute(oc + ["get", "is", stream, "--ignore-not-found", "-o", "name"]):
        subprocess.run(oc + ["create", "imagestream", stream], check=True)
    spec = {"apiVersion": "build.openshift.io/v1", "kind": "BuildConfig",
            "metadata": {"name": config},
            "spec": {"source": {"type": "Binary", "binary": {}},
                     "nodeSelector": {"kubernetes.io/arch": "amd64"},
                     "strategy": {"type": "Docker", "dockerStrategy": {
                         "noCache": True, "dockerfilePath": "Containerfile",
                         "buildArgs": [{"name": "BASE", "value": base}]}},
                     "output": {"to": {"kind": "ImageStreamTag", "name": stream + ":" + tag}}}}
    execute(oc + ["create", "-f", "-"], input=json.dumps(spec))
    build = execute(oc + ["start-build", config, "--from-dir=" + str(context), "-o", "name"])
    subprocess.run(oc + ["logs", "-f", build, "--pod-running-timeout=15m"], check=True)
    phase = execute(oc + ["get", build, "-o", "jsonpath={.status.phase}"])
    if phase in {"Failed", "Error", "Cancelled"}:
        raise ValueError(f"{build} ended in {phase}; inspect the build log")
    subprocess.run(oc + ["wait", "--for=jsonpath={.status.phase}=Complete", build,
                         "--timeout=10m"], check=True)
    digest = execute(oc + ["get", build, "-o", "jsonpath={.status.output.to.imageDigest}"])
    actual = execute(oc + ["get", "istag", stream + ":" + tag, "-o", "jsonpath={.image.metadata.name}"])
    if not digest or digest != actual:
        raise ValueError("Build and ImageStreamTag identities differ")
    repo = execute(oc + ["get", "is", stream, "-o", "jsonpath={.status.dockerImageRepository}"])
    return repo + "@" + digest


def mirror_openshift(source, registry, tag):
    """Copy a verified OpenShift digest through the registry route using local logins."""
    _, path = source.split("/", 1)
    name, digest = path.rsplit("/", 1)[1].split("@")
    destination = registry + "/" + name
    host = execute(["oc", "registry", "info", "--public"])
    with tempfile.TemporaryDirectory() as tmp:
        auth = str(Path(tmp) / "registry.json")
        execute(["oc", "registry", "login", "--registry=" + host, "--to=" + auth])
        subprocess.run(["skopeo", "copy", "--src-authfile", auth, "--retry-times", "2",
                        "--preserve-digests", "docker://" + host + "/" + path,
                        "docker://" + destination + ":" + tag], check=True)
    for suffix in [":" + tag, "@" + digest]:
        raw = subprocess.check_output(["skopeo", "inspect", "--raw", "docker://" + destination + suffix])
        if "sha256:" + hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("registry manifest mismatch for " + destination + suffix)
    return destination + "@" + digest


def cluster_check(project, name, image, tag, script):
    oc = ["oc", "-n", project]
    pod = "check-" + name + "-" + tag
    spec = {"apiVersion": "v1", "kind": "Pod", "metadata": {"name": pod},
            "spec": {"restartPolicy": "Never", "automountServiceAccountToken": False,
                     "activeDeadlineSeconds": 900, "nodeSelector": {"kubernetes.io/arch": "amd64"},
                     "containers": [{"name": "check", "image": image,
                                     "command": ["/bin/bash", "-c", script, "check", name],
                                     "securityContext": {"allowPrivilegeEscalation": False,
                                                         "capabilities": {"drop": ["ALL"]},
                                                         "runAsNonRoot": True,
                                                         "seccompProfile": {"type": "RuntimeDefault"}}}]}}
    execute(oc + ["create", "-f", "-"], input=json.dumps(spec))
    try:
        # Short-lived checks can finish before Ready is observed. Wait for termination.
        deadline = time.monotonic() + 960
        while True:
            state = json.loads(execute(oc + ["get", "pod", pod, "-o", "json"]))["status"]
            if state["phase"] in ("Succeeded", "Failed"):
                break
            if time.monotonic() > deadline:
                raise ValueError(f"timed out waiting for {pod}")
            time.sleep(5)
        logs = execute(oc + ["logs", pod])
        if state["phase"] != "Succeeded":
            raise ValueError(f"{name} check failed: {logs[-1000:]}")
        image_id = state["containerStatuses"][0]["imageID"]
        if image_id.split("@")[-1] != image.split("@")[-1]:
            raise ValueError("running image differs from published image")
        return logs
    finally:
        subprocess.run(oc + ["delete", "pod", pod], check=True)


def save_evidence(output, images, checks, project):
    if set(checks) != set(images) - {"smoke"}:
        raise ValueError("every workload needs an image check before recording a release")
    write_release(output, images)
    evidence = {"builder": "openshift" if project else "podman",
                "platform": "linux/amd64", "inputs_sha256": sha(output / "inputs.lock.yaml"),
                "assets_sha256": sha(ROOT / "assets/manifest.yaml"), "images": images,
                "tests": {}}
    for name, logs in checks.items():
        bom, = [line[4:] for line in logs.splitlines() if line.startswith("BOM=")]
        record = json.loads(bom)
        record["metadata"] = {"component": {"type": "container", "name": name, "version": images[name]}}
        (output / (name + ".cdx.json")).write_text(json.dumps(record, indent=2) + "\n")
        evidence["tests"][name] = {"status": "passed", "script_sha256": sha(ROOT / "tests/check-image.sh")}
    shutil.copyfile(ROOT / "assets/manifest.yaml", output / "assets.yaml")
    (output / "provenance.json").write_text(json.dumps(evidence, indent=2) + "\n")


def build(args, mapping, local, verify_files, pinned):
    plan = mapping(ROOT / "images/build.yaml")
    bases = mapping(ROOT / "images/bases.lock.yaml")
    locked = verify_files("images/inputs.lock.yaml", "build input")
    if plan["version"] != 1 or set(plan["targets"]) != {"smoke", *TARGETS, *TRANSPORT, *MAT, *WAREHOUSE}:
        raise ValueError("unexpected version or targets in images/build.yaml")
    if bool(args.project or args.registry) != bool(args.output):
        raise ValueError("publication needs --output and either --registry or --project")
    if args.registry and not re.fullmatch(r"[a-z0-9.-]+(:[0-9]+)?/[a-z0-9._/-]+", args.registry):
        raise ValueError("use registry-host/project")
    if args.output and args.output.exists() and any(args.output.iterdir()):
        raise ValueError("choose an empty release directory")
    if args.project and not re.fullmatch(r"[a-z]([-a-z0-9]*[a-z0-9])?", args.project):
        raise ValueError("invalid build project")
    tag = uuid.uuid4().hex[:12]
    images, checks = {}, {}
    order = []
    parents = {}
    if args.target in MAT or args.target == "warehouse-worker":
        if not args.parent_release:
            raise ValueError("mat targets require --parent-release with the qualified Phase 3 digest")
        target = plan['targets'][args.target]
        key = target['buildArgs']['BASE']
        parent = pinned(mapping(args.parent_release / 'images.yaml').get(key))
        if parent.split('@')[1] != target['parentDigest']:
            raise ValueError('mat parent differs from the qualified Phase 3 digest')
        parents[key] = parent
    elif getattr(args, 'parent_release', None):
        raise ValueError('--parent-release is for mat targets')

    def include(name, stack):
        if name in stack:
            raise ValueError(f"build dependency cycle at {name}")
        if name not in order:
            for parent in plan["targets"][name]["parents"]:
                if parent not in parents:
                    include(parent, stack + [name])
            order.append(name)

    for root in (TARGETS if args.target == "phase2" else TRANSPORT if args.target == "transport" else [args.target]):
        include(root, [])
    for name in order:
        target = plan["targets"][name]
        context = local(target["context"])
        recipe = local(target["recipe"])
        if not local(target["test"]).is_file() or target["platform"] != "linux/amd64":
            raise ValueError(f"missing test or unsupported platform for {name}")
        key = target["buildArgs"]["BASE"]
        if target["parents"] != ([key] if key in TARGETS else []):
            raise ValueError(f"inconsistent parent for {name}")
        base = parents[key] if key in parents else images[key] if key in TARGETS else pinned(bases[key])
        files = [local(path) for path in locked if context in local(path).parents]
        if not files or target["recipe"] not in locked:
            raise ValueError(f"unlocked context or recipe for {name}")
        dest = "localhost/physical-ai-" + name + ":dev"
        command = ["podman", "build", "--platform", target["platform"], "--format", "oci",
                   "--no-cache", "--build-arg", "BASE=" + base, "-t", dest]
        if args.dry_run:
            print("OpenShift binary build " + args.project + " " + name + " BASE=" + base
                  if args.project else shlex.join(command + ["-f", str(recipe), str(context)]))
            if args.registry:
                print("Publish", args.registry + "/physical-ai-" + name)
            images[name] = dest
            continue
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            for source in files:
                path = work / source.relative_to(context)
                path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, path)
                path.chmod(0o644)
            shutil.copyfile(recipe, work / "Containerfile")
            if args.project:
                images[name] = pinned(openshift(name, work, base, args.project, tag))
                if name != "smoke":
                    checks[name] = cluster_check(args.project, name, images[name], tag,
                                                 local(target["test"]).read_text())
                continue
            subprocess.run(command + [str(work)], check=True)
            if name != "smoke":
                with local(target["test"]).open() as check:
                    checks[name] = execute(["podman", "run", "--rm", "-i", "--platform", target["platform"],
                                    "--user", "12345:0", "--entrypoint", "/bin/bash", dest,
                                    "-s", "--", name], stdin=check)
            images[name] = dest
            if args.registry:
                repo = args.registry + "/physical-ai-" + name
                digest = work / "digest"
                subprocess.run(["podman", "push", "--digestfile", str(digest),
                                dest, repo + ":" + tag], check=True)
                ref = pinned(repo + "@" + digest.read_text().strip())
                raw = subprocess.check_output(["skopeo", "inspect", "--raw", "docker://" + ref])
                if not ref.endswith("@sha256:" + hashlib.sha256(raw).hexdigest()):
                    raise ValueError("remote digest mismatch for " + name)
                images[name] = ref
    if args.output and not args.dry_run:
        if args.project and args.registry:
            # Keep a usable internal release even if the external copy is interrupted.
            save_evidence(args.output / "integrated", images, checks, args.project)
            mirrored = {name: pinned(mirror_openshift(ref, args.registry, tag))
                        for name, ref in images.items()}
            save_evidence(args.output, mirrored, checks, args.project)
        else:
            save_evidence(args.output, images, checks, args.project)
