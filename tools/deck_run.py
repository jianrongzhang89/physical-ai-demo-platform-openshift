#!/usr/bin/env python3
"""Phase 6: reproduce the transfer-deck fine-tuning on site infrastructure.

Compiles the content-addressed KFP pipeline from the frozen training-time
code (components/warehouse/training-time), submits adapt/test runs to the
site Data Science Pipelines service, and retrieves verified results from
the site object store. Mirrors the research release_deck.py flow, minus
dataset staging: the frozen manifests already live in the site object
store and are reused by digest.

Set DECK_RUN_OUTPUT to place the run records elsewhere (default
out/phase6) and TRAINING_IMAGE_RELEASE to point at another release
images.yaml for the training image (default: the Phase 6 build).
"""
import argparse
import base64
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

from kfp import Client, compiler, dsl, kubernetes

NS = "warehouse-energy"
BUCKET = "warehouse-missions"
BASE = "mission-learning/transfer-deck"
EXPERIMENT = "Warehouse mission learning"
RUNNER = "pipeline-runner-mission"
SECRET = "mission-artifact-store"
EXPECTED_CODE = "2483105fa51a84c11b22b0c7ef0c2bce666551abdb8496d7d79bfe60e5e0d663"
CODE_FILES = ("model.py", "train.py", "pipeline_task.py", "deck_model.py", "deck_task.py", "protocol.json")

ROOT = Path(__file__).resolve().parents[1]
CODE_DIR = ROOT / "components/warehouse/training-time"
OUT = ROOT / os.environ.get("DECK_RUN_OUTPUT", "out/phase6")


def oc(*args):
    return subprocess.check_output(["oc", *args], text=True).strip()


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def write(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def code_digest():
    files = {n: CODE_DIR / n for n in CODE_FILES}
    return hashlib.sha256(
        b"".join(n.encode() + b"\0" + p.read_bytes() for n, p in sorted(files.items()))
    ).hexdigest()


def site_image():
    import os

    import yaml

    override = os.environ.get("TRAINING_IMAGE_RELEASE")
    source = Path(override) if override else OUT / "warehouse-training-build/images.yaml"
    images = yaml.safe_load(source.read_text())
    return images["warehouse-training"]


def compile_pipeline(phase, path):
    code = code_digest()
    if code != EXPECTED_CODE:
        raise ValueError("Training-time code drifted: " + code)
    image = site_image()
    cm = "mission-deck-code-" + code[:16]

    @dsl.container_component
    def run_stage(dataset: str, run: str):
        return dsl.ContainerSpec(
            image=image,
            command=["python", "/opt/mission/deck_task.py"],
            args=[phase, dataset, run, code, image],
        )

    @dsl.pipeline(name="warehouse-transfer-deck-" + phase)
    def pipeline(dataset: str):
        task = run_stage(dataset=dataset, run=dsl.PIPELINE_JOB_ID_PLACEHOLDER).set_caching_options(False)
        task.set_display_name(
            "Fine-tune bay head and calibrate bounds"
            if phase == "adapt"
            else "Compare frozen policies on matched trips"
        )
        task.set_cpu_request("250m").set_cpu_limit("4")
        task.set_memory_request("768Mi").set_memory_limit("4Gi")
        kubernetes.use_config_map_as_volume(task, cm, "/opt/mission")
        kubernetes.use_secret_as_env(
            task, SECRET, {"accesskey": "AWS_ACCESS_KEY_ID", "secretkey": "AWS_SECRET_ACCESS_KEY"}
        )

    compiler.Compiler().compile(pipeline_func=pipeline, package_path=str(path))
    return image


def client():
    host = "https://" + oc("get", "route", "ds-pipeline-mission", "-n", NS, "-o", "jsonpath={.spec.host}")
    return Client(host=host, existing_token=oc("whoami", "-t"), namespace=NS), host


def experiment(kfp):
    found = kfp.list_experiments(namespace=NS).experiments or []
    match = next((e for e in found if e.display_name == EXPERIMENT), None)
    if match is None:
        match = kfp.create_experiment(EXPERIMENT, namespace=NS)
    return match


def submit(phase, manifest):
    out = OUT / phase
    out.mkdir(parents=True, exist_ok=True)
    if (out / "run.json").exists():
        raise ValueError("Run already submitted: " + str(out / "run.json"))
    path = out / "pipeline.yaml"
    image = compile_pipeline(phase, path)
    kfp, host = client()
    title = "Warehouse transfer deck " + phase
    pid = kfp.get_pipeline_id(title)
    if not pid:
        pid = kfp.upload_pipeline(str(path), pipeline_name=title, namespace=NS).pipeline_id
    vname = "revision-" + sha(path)[:16]
    versions = kfp.list_pipeline_versions(pid, page_size=100).pipeline_versions or []
    version = next((v for v in versions if v.display_name == vname), None)
    if version is None:
        version = kfp.upload_pipeline_version(str(path), vname, pipeline_id=pid)
    exp = experiment(kfp)
    r = kfp.run_pipeline(
        exp.experiment_id,
        title + " " + manifest[:12],
        pipeline_id=pid,
        version_id=version.pipeline_version_id,
        params=dict(dataset=manifest),
        enable_caching=False,
        service_account=RUNNER,
    )
    write(
        out / "run.json",
        dict(
            run_id=r.run_id,
            endpoint=host,
            pipeline_id=pid,
            pipeline_version_id=version.pipeline_version_id,
            code_sha256=code_digest(),
            dataset_sha256=manifest,
            image=image,
        ),
    )
    print(json.dumps(read(out / "run.json")))


def status(phase):
    record = read(OUT / phase / "run.json")
    r = client()[0].get_run(record["run_id"])
    print(record["run_id"], str(r.state))


def store_at(endpoint):
    import boto3

    cred = json.loads(oc("get", "secret", SECRET, "-n", NS, "-o", "json"))["data"]
    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        region_name="us-east-1",
        aws_access_key_id=base64.b64decode(cred["accesskey"]).decode(),
        aws_secret_access_key=base64.b64decode(cred["secretkey"]).decode(),
    )


def retrieve(phase, endpoint, wait):
    record = read(OUT / phase / "run.json")
    kfp, _ = client()
    while True:
        r = kfp.get_run(record["run_id"])
        state = str(r.state)
        if not wait or state not in ("RUNNING", "PENDING"):
            break
        print("state:", state, flush=True)
        time.sleep(20)
    if state != "SUCCEEDED":
        raise RuntimeError("Run state " + state)
    store = store_at(endpoint)
    result = json.loads(
        store.get_object(Bucket=BUCKET, Key=f"{BASE}/runs/{record['run_id']}/result.json")["Body"].read()
    )
    if result["pipeline_run"] != record["run_id"] or any(
        record[k] != result[k] for k in ("dataset_sha256", "code_sha256", "image")
    ):
        raise ValueError("Pipeline identity mismatch")
    checkpoints = OUT / (phase + "-checkpoints")
    for name, ref in result["files"].items():
        folder = checkpoints if name.endswith(".pt") else OUT / phase
        folder.mkdir(parents=True, exist_ok=True)
        store.download_file(BUCKET, ref["key"], str(folder / name))
        if sha(folder / name) != ref["sha256"]:
            raise ValueError("Artifact readback mismatch: " + name)
        print("verified:", folder / name, ref["sha256"][:16])
    write(OUT / phase / ("release.json" if phase == "adapt" else "evaluation.json"), result)
    write(
        OUT / phase / "run.json",
        dict(
            record,
            state=state,
            created_at=r.created_at.isoformat(),
            finished_at=r.finished_at.isoformat(),
        ),
    )


def register(phase):
    """Verify the reproduced candidate against the model registry.

    The registered version name is content-addressed (v3-<checkpoint sha>),
    so a bit-identical reproduction must resolve to the existing registered
    artifact. This mirrors the research release_deck.register flow: resolve
    the registered parent (v1), then require the registered v3 version and
    artifact to match the reproduced release on every content-bearing
    property. pipeline_run and image record the run that first published
    the checkpoint; a reproduction necessarily differs there and is
    reported, not enforced.
    """
    import urllib.parse
    import urllib.request

    release = read(OUT / phase / "release.json")
    host = oc(
        "get", "route", "warehouse-mission-registry-https", "-n", "rhoai-model-registries",
        "-o", "jsonpath={.spec.host}",
    )
    url = f"https://{host}/api/model_registry/v1alpha3"
    headers = {"Authorization": "Bearer " + oc("whoami", "-t"), "Content-Type": "application/json"}

    def api(path):
        request = urllib.request.Request(url + path, headers=headers)
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)

    parent_reg = None
    # resolve the parent (v1) from the registry itself: the oldest version of the registered model
    model = api("/registered_models?name=warehouse-mission-cost&pageSize=100")
    matches = [m for m in model["items"] if m["name"] == "warehouse-mission-cost"]
    if len(matches) != 1:
        raise ValueError("Ambiguous registered model")
    model = matches[0]
    versions = api(f"/registered_models/{model['id']}/versions?pageSize=100")
    items = versions.get("items") or []
    if not items:
        raise ValueError("No registered versions")
    # resolve the parent (v1): the registered version whose artifact hashes to parent_sha256
    parent_version = None
    for v in items:
        arts = api(f"/model_versions/{v['id']}/artifacts?pageSize=100").get("items") or []
        for a in arts:
            if a.get("customProperties", {}).get("sha256", {}).get("string_value") == release["parent_sha256"]:
                parent_version = (v, a)
    if parent_version is None:
        raise ValueError("Registered parent (v1) not found")
    ref = release["files"]["v3.pt"]
    version = next((v for v in items if v["name"] == "v3-" + ref["sha256"][:12]), None)
    if version is None:
        raise ValueError("Reproduced candidate is not registered")
    artifacts = api(f"/model_versions/{version['id']}/artifacts?pageSize=100").get("items") or []
    artifact = next((a for a in artifacts if a["name"] == "checkpoint-" + ref["sha256"][:12]), None)
    if artifact is None:
        raise ValueError("Registered artifact missing")
    props = version["customProperties"]
    content_checks = dict(
        parent_sha256=props["parent_sha256"]["string_value"] == release["parent_sha256"],
        dataset_sha256=props["dataset_sha256"]["string_value"] == release["dataset_sha256"],
        code_sha256=props["code_sha256"]["string_value"] == release["code_sha256"],
        split_sha256=props["split_sha256"]["string_value"] == release["split_sha256"],
        artifact_sha256=artifact["customProperties"]["sha256"]["string_value"] == ref["sha256"],
        artifact_uri=artifact["uri"] == ref["uri"],
        registered_model=version["registeredModelId"] == model["id"],
    )
    readback = dict(
        endpoint=url,
        model=model,
        parent=dict(version=parent_version[0], artifact=parent_version[1]),
        version=version,
        artifact=artifact,
        content_checks=content_checks,
        first_publication=dict(
            pipeline_run=props["pipeline_run"]["string_value"],
            image=props["image"]["string_value"],
            note="The run that first published this checkpoint; the Phase 6 reproduction produced identical bytes from run "
            + release["pipeline_run"]
            + " on the site-built image.",
        ),
    )
    if not all(content_checks.values()):
        raise ValueError("Registry readback differs from the reproduced release")
    write(OUT / phase / "registry-readback.json", readback)
    print(json.dumps(dict(checks=content_checks, passed=all(content_checks.values())), indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("compile", "submit", "status", "retrieve", "register"))
    p.add_argument("phase", choices=("adapt", "test"))
    p.add_argument("--manifest", help="frozen manifest digest (submit)")
    p.add_argument("--endpoint", help="S3 endpoint through a project port-forward (retrieve)")
    p.add_argument("--wait", action="store_true", help="poll until the run reaches a terminal state")
    a = p.parse_args()
    if a.action == "compile":
        out = OUT / a.phase
        out.mkdir(parents=True, exist_ok=True)
        image = compile_pipeline(a.phase, out / "pipeline.yaml")
        print("compiled:", out / "pipeline.yaml")
        print("image:", image)
        print("code:", code_digest())
    elif a.action == "submit":
        if not a.manifest:
            p.error("submit requires --manifest")
        submit(a.phase, a.manifest)
    elif a.action == "status":
        status(a.phase)
    elif a.action == "register":
        register(a.phase)
    else:
        if not a.endpoint:
            p.error("retrieve requires --endpoint")
        retrieve(a.phase, a.endpoint, a.wait)
