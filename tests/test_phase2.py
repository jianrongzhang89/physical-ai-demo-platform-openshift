import json
from pathlib import Path
import runpy
import shutil
import ssl
import sys
import threading
import unittest

import yaml
import test_platform
from test_platform import ROOT

sys.path.insert(0, str(ROOT / "tools"))
import builds


class PhaseTwo(unittest.TestCase):
    setUp = test_platform.Platform.setUp
    demo = test_platform.Platform.demo

    def release(self):
        images = {name: f"registry.example.org/demo/{name}@sha256:" + "1" * 64 for name in builds.TARGETS}
        builds.write_release(self.tmp, images)
        return images

    def test_plans(self):
        local = self.demo("build", "phase2", "--dry-run")
        cluster = self.demo("build", "phase2", "--project", "builds", "--output",
                            self.tmp / "release", "--dry-run")
        for name in builds.TARGETS:
            self.assertIn(name, local)
            self.assertIn(name, cluster)
        self.assertLess(local.index("robotics-base"), local.index("hotel-patrol"))
        self.assertNotIn("latest", local)
        self.demo("build", "phase2", "--registry", "registry.example.org/team", error="--output")

    def test_binary_context_and_published_digests(self):
        from argparse import Namespace
        from unittest.mock import patch
        cli = runpy.run_path(str(ROOT / "tools/demo"))
        output = self.tmp / "published"
        args = Namespace(target="phase2", project="test-build", registry=None,
                         dry_run=False, output=output)
        built = {}

        def submit(name, work, base, project, tag):
            self.assertEqual(project, args.project)
            self.assertEqual((work / "Containerfile").read_bytes(),
                             (ROOT / "images" / name / "Containerfile").read_bytes())
            self.assertFalse(list(work.rglob("*.pt")))
            self.assertFalse(list(work.rglob("*.key")))
            self.assertFalse(list(work.rglob("*.pyc")))
            if name == "hotel-patrol":
                self.assertEqual(base, built["robotics-base"])
            built[name] = f"registry.example.org/demo/{name}@sha256:" + str(len(built) + 1) * 64
            return built[name]

        with patch.object(builds, "openshift", side_effect=submit), patch.object(
                builds, "cluster_check", return_value='BOM={"components":[]}') as check:
            builds.build(args, cli["mapping"], cli["local"], cli["verify_files"], cli["pinned"])
        self.assertEqual(check.call_count, 4)
        self.assertEqual(yaml.safe_load((output / "images.yaml").read_text()), built)
        self.assertEqual(set(json.loads((output / "provenance.json").read_text())["tests"]), set(built))
        self.demo("verify", "model-serving", "--release", output)

    def test_combined_build_preserves_internal_release(self):
        from argparse import Namespace
        from unittest.mock import patch
        cli = runpy.run_path(str(ROOT / "tools/demo"))
        args = Namespace(target="sam3-server", project="test-build", registry="registry.example.org/team",
                         dry_run=False, output=self.tmp / "mirrored")
        digest = "@sha256:" + "a" * 64
        source = "internal.example.org/test-build/physical-ai-sam3-server" + digest
        external = args.registry + "/physical-ai-sam3-server" + digest
        internal = args.output / "integrated"
        with patch.object(builds, "openshift", return_value=source), patch.object(
                builds, "cluster_check", return_value='BOM={"components":[]}'), patch.object(
                builds, "mirror_openshift", return_value=external) as mirror:
            builds.build(args, cli["mapping"], cli["local"], cli["verify_files"], cli["pinned"])
        self.assertEqual(mirror.call_args.args[:2], (source, args.registry))
        for directory, ref in [(internal, source), (args.output, external)]:
            self.assertEqual(yaml.safe_load((directory / "model-serving.yaml").read_text())["image"], ref)
            self.assertEqual(json.loads((directory / "provenance.json").read_text())["images"],
                             {"sam3-server": ref})
        self.assertEqual((internal / "serving-identity.json").read_bytes(),
                         (args.output / "serving-identity.json").read_bytes())

    def test_image_check_waits_for_completion_before_logs(self):
        from unittest.mock import patch
        image = "registry.example.org/team/check@sha256:" + "2" * 64
        for phase, actual, error in [("Succeeded", image, None),
                                     ("Succeeded", image[:-1] + "3", "image differs"),
                                     ("Failed", image, "check failed")]:
            responses = ["created", json.dumps({"status": {"phase": "Pending"}}),
                         json.dumps({"status": {"phase": phase, "containerStatuses": [{"imageID": actual}]}}),
                         "BOM={}"]
            with self.subTest(phase=phase, actual=actual), patch.object(
                    builds, "execute", side_effect=responses) as execute, patch.object(
                    builds.time, "sleep"), patch.object(builds.subprocess, "run") as cleanup:
                args = ("test-build", "sam3-adapter", image, "test", "true")
                if error:
                    with self.assertRaisesRegex(ValueError, error):
                        builds.cluster_check(*args)
                else:
                    self.assertEqual(builds.cluster_check(*args), "BOM={}")
                self.assertEqual([c.args[0][3] for c in execute.call_args_list],
                                 ["create", "get", "get", "logs"])
                self.assertEqual(cleanup.call_args.args[0][-3:], ["delete", "pod", "check-sam3-adapter-test"])

    def test_mirror_reads_back_tag_and_digest(self):
        from hashlib import sha256
        from unittest.mock import patch
        manifest = b'{"schemaVersion":2}'
        suffix = "@sha256:" + sha256(manifest).hexdigest()
        source = "internal.example.org/dev/physical-ai-sam3-adapter" + suffix
        dest = "registry.example.org/team/physical-ai-sam3-adapter"
        with patch.object(builds, "execute", side_effect=["route.example.org", ""]), \
                patch.object(builds.subprocess, "run") as copy, \
                patch.object(builds.subprocess, "check_output", return_value=manifest) as read:
            actual = builds.mirror_openshift(source, "registry.example.org/team", "build123")
            self.assertEqual(actual, dest + suffix)
            args = copy.call_args.args[0]
            self.assertIn("--preserve-digests", args)
            self.assertEqual(args[-2], "docker://route.example.org/dev/physical-ai-sam3-adapter" + suffix)
            self.assertEqual(args[-1], "docker://" + dest + ":build123")
            self.assertEqual([c.args[0][-1] for c in read.call_args_list],
                             [args[-1], "docker://" + actual])
        with patch.object(builds, "execute", side_effect=["route.example.org", ""]), \
                patch.object(builds.subprocess, "run"), \
                patch.object(builds.subprocess, "check_output", return_value=b"different"):
            with self.assertRaisesRegex(ValueError, "manifest mismatch"):
                builds.mirror_openshift(source, "registry.example.org/team", "build123")

    def test_checkpoint(self):
        fake = self.tmp / "sam3.pt"
        fake.write_bytes(b"wrong checkpoint")
        self.demo("weights", fake, error="checkpoint checksum mismatch")

    def test_model_serving(self):
        images = self.release()
        site = self.tmp / "site"
        site.mkdir()
        (site / "model-serving.yaml").write_text(
            "checkpointClaim: local-weights\ntlsSecret: site-tls\nclientNamespace: tour-project\n")
        flags = ["--site", site, "--release", self.tmp]
        text = self.demo("render", "model-serving", "--namespace", "inference",
                         "--name", "demo", *flags)
        objects = {o["kind"]: o for o in yaml.safe_load_all(text) if o}
        for item in objects.values():
            self.assertEqual(item["metadata"]["namespace"], "inference")
        spec = objects["ServingRuntime"]["spec"]
        self.assertEqual(spec["containers"][0]["image"], images["sam3-server"])
        self.assertEqual(spec["volumes"][0]["persistentVolumeClaim"]["claimName"], "local-weights")
        self.assertTrue(spec["volumes"][0]["persistentVolumeClaim"]["readOnly"])
        self.assertEqual(spec["volumes"][1]["secret"]["secretName"], "site-tls")
        policy = objects["NetworkPolicy"]["spec"]
        self.assertEqual(policy["egress"], [])
        self.assertIn("tour-project", str(policy["ingress"]))
        listener = int(next(e["value"] for e in spec["containers"][0]["env"] if e["name"] == "DATA_PORT"))
        service_port, = objects["Service"]["spec"]["ports"]
        self.assertEqual(service_port["port"], 8443)
        self.assertNotIn(listener, {8080, 8443, 8643})  # health and platform proxy listeners
        self.assertEqual(service_port["targetPort"], listener)
        self.assertEqual(policy["ingress"][0]["ports"], [{"protocol": "TCP", "port": listener}])
        self.assertEqual(policy["podSelector"]["matchLabels"], objects["Service"]["spec"]["selector"])
        self.assertIn("spiffe://tour-project/sa/demo-model-serving", objects["ConfigMap"]["data"]["clients.json"])
        self.assertNotIn("Route", objects)
        self.assertNotIn("Secret", objects)
        path = self.tmp / "serving-identity.json"
        identity = json.loads(path.read_text())
        identity["weights_sha256"] = "0" * 64
        path.write_text(json.dumps(identity))
        self.demo("verify", "model-serving", *flags, error="serving release identity mismatch")

    def test_existing_checkpoint_fails_closed_before_install(self):
        from unittest.mock import Mock, patch
        self.release()
        site = self.tmp / "site"
        site.mkdir()
        (site / "model-serving.yaml").write_text(
            "checkpointClaim: local-weights\ntlsSecret: site-tls\nclientNamespace: tour-project\n")
        flags = ["--name", "demo", "--namespace", "inference", "--release", str(self.tmp), "--site", str(site)]
        rendered = self.demo("render", "model-serving", *flags)
        main = runpy.run_path(str(ROOT / "tools/serve"))["main"]
        run = Mock()
        with patch.object(sys, "argv", ["serve", *flags, "--use-existing-checkpoint"]), patch.dict(
                main.__globals__, run=run, execute=Mock(side_effect=[rendered, "bad  /models/sam3.pt"]),
                check_id=Mock(), issue=Mock(side_effect=AssertionError("unexpected TLS provisioning"))):
            with self.assertRaisesRegex(ValueError, "checkpoint checksum mismatch"):
                main()
        writes = [json.loads(call.kwargs["input"]) for call in run.call_args_list
                  if call.args[3:6] == ("create", "-f", "-")]
        self.assertEqual([obj["kind"] for obj in writes], ["Pod"])
        spec = writes[0]["spec"]
        self.assertEqual(spec["volumes"][0]["persistentVolumeClaim"], {"claimName": "local-weights", "readOnly": True})
        self.assertTrue(spec["containers"][0]["volumeMounts"][0]["readOnly"])
        self.assertEqual(run.call_args.args[3:6], ("delete", "pod", "demo-model-serving-verify"))

    def test_hotel_inputs(self):
        hotel = (ROOT / "images/hotel-patrol/Containerfile").read_text()
        script_copy, = [s for s in hotel.splitlines() if s.startswith("COPY scripts/phase8_lift_payload")]
        self.assertEqual(len(script_copy.split()), 6)
        self.assertTrue(script_copy.endswith("/opt/ros2-demo/scripts/"))
        self.assertIn("colcon test-result", hotel)
        entries = (ROOT / "components/hotel/locks/runtime-asset-sha256.txt").read_text().splitlines()
        self.assertEqual(sum("/hotel-assets/" in item for item in entries), 142)
        self.assertEqual(sum("/phase8-maps/" in item for item in entries), 6)
        for target in builds.TARGETS:
            recipe = (ROOT / "images" / target / "Containerfile").read_text()
            for line in recipe.splitlines():
                if line.startswith("COPY "):
                    for item in line.split()[1:-1]:
                        self.assertTrue(list((ROOT / "components/hotel").glob(item)), item)


# Model weights and CUDA are deliberately absent. The real HTTP client and server
# exchange the two reference frames using a deterministic test backend.
class MutualTLS(unittest.TestCase):
    setUp = test_platform.Platform.setUp
    release = PhaseTwo.release

    def test_frames(self):
        try:
            import numpy as np
            from PIL import Image
        except ImportError:
            self.skipTest("install tests/requirements.txt to run the mTLS integration test")
        sys.path[:0] = [str(builds.APPS / "semantic-model-server"), str(builds.APPS / "semantic-perception")]
        from server import ModelService, BoundedServer
        from sam3_backend import LocalSam3Backend
        from qualify_sam3 import qualify

        self.release()
        uri = "spiffe://demo/sa/demo-model-serving"
        runpy.run_path(str(ROOT / "tools/serve"))["issue"](self.tmp, "localhost", uri)
        shutil.copy(self.tmp / "ca.crt", self.tmp / "server-ca.crt")
        for frame in (ROOT / "assets/frames").glob("*.jpg"):
            shutil.copy(frame, self.tmp)
        with Image.open(self.tmp / "initial.jpg") as positive:
            pixels = positive.convert("RGB").tobytes()

        class Replay:
            def infer(self, image, prompt, threshold):
                if image.tobytes() == pixels:
                    return np.ones((1, image.height, image.width)), np.array([0.9])
                return np.empty((0, image.height, image.width)), np.array([])

        service = ModelService({uri: [["robot_1", "camera/color"]]})
        service.backend = LocalSam3Backend(Replay())
        service.identity = json.loads((self.tmp / "serving-identity.json").read_text())
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.verify_mode = ssl.CERT_REQUIRED
        tls.load_cert_chain(self.tmp / "server.crt", self.tmp / "server.key")
        tls.load_verify_locations(self.tmp / "ca.crt")
        with BoundedServer(("127.0.0.1", 0), service, tls=tls) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                result = qualify(f"https://localhost:{server.server_port}", self.tmp, self.tmp)
                self.assertTrue(result["identity_mismatch_rejected"])
                self.assertEqual(result["tile-negative"], 0)
                self.assertGreater(result["initial"], 0)
            finally:
                server.shutdown()
                thread.join()
