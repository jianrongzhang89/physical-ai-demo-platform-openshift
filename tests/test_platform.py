"""Offline acceptance tests. Run commands outside the checkout to catch cwd assumptions."""
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]


class Platform(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name).resolve()
        self.repo = ROOT

    def demo(self, *args, error=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("DEMO_", "HELM_"))}
        result = subprocess.run([self.repo / "tools/demo", *args], cwd=self.tmp,
                                env=env, capture_output=True, text=True)
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)
            self.assertNotIn("Traceback", result.stderr)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def sandbox(self):
        self.repo = self.tmp / "copy"
        for directory in ["charts", "assets", "pipelines", "components", "tools",
                          "images", "releases", "sites", "tests"]:
            shutil.copytree(ROOT / directory, self.repo / directory,
                            ignore=shutil.ignore_patterns("local", "__pycache__", "*.tgz"))

    def render(self, project, name, *flags):
        output = self.demo("render", "smoke", "--namespace", project, "--name", name, *flags)
        resources = {}
        for obj in yaml.safe_load_all(output):
            if not obj:
                continue
            self.assertEqual(project, obj["metadata"]["namespace"])
            self.assertNotIn(obj["kind"], resources)
            resources[obj["kind"]] = obj
        deployment = resources["Deployment"]["spec"]
        service = resources["Service"]
        selector = service["spec"]["selector"]
        self.assertEqual(name, selector["app.kubernetes.io/instance"])
        self.assertEqual(selector, deployment["selector"]["matchLabels"])
        labels = deployment["template"]["metadata"]["labels"]
        self.assertLessEqual(selector.items(), labels.items())
        policy = resources["NetworkPolicy"]["spec"]
        self.assertEqual(selector, policy["podSelector"]["matchLabels"])
        self.assertEqual(selector, policy["ingress"][0]["from"][0]["podSelector"]["matchLabels"])
        spec = deployment["template"]["spec"]
        self.assertEqual(spec["serviceAccountName"], resources["ServiceAccount"]["metadata"]["name"])
        self.assertFalse(resources["ServiceAccount"]["automountServiceAccountToken"])
        self.assertEqual(spec["volumes"][0]["configMap"]["name"], resources["ConfigMap"]["metadata"]["name"])
        self.assertRegex(spec["containers"][0]["image"], r"@sha256:[0-9a-f]{64}$")
        return resources

    def test_two_projects(self):
        first = self.render("project-a", "tour-a")
        second = self.render("project-b", "tour-b")
        self.assertNotIn("Route", first)
        self.assertEqual(len(first["NetworkPolicy"]["spec"]["ingress"][0]["from"]), 1)
        a, b = first["Service"], second["Service"]
        self.assertNotEqual(a["metadata"]["name"], b["metadata"]["name"])
        self.assertNotEqual(a["spec"]["selector"], b["spec"]["selector"])

    def test_overlay(self):
        (self.tmp / "smoke.yaml").write_text(
            "viewer: {enabled: true}\nservice: {port: 80}\nresources: {limits: {memory: 64Mi}}\n")
        objects = self.render("project-c", "tour-c", "--site", self.tmp)
        service = objects["Service"]
        self.assertEqual(service["spec"]["ports"][0]["port"], 80)
        route = objects["Route"]["spec"]
        self.assertEqual(route["to"]["name"], service["metadata"]["name"])
        self.assertEqual(route["tls"]["termination"], "edge")
        self.assertIn("namespaceSelector", objects["NetworkPolicy"]["spec"]["ingress"][0]["from"][1])
        container = objects["Deployment"]["spec"]["template"]["spec"]["containers"][0]
        self.assertEqual(container["resources"]["limits"]["memory"], "64Mi")

    def test_preflight_and_build_plan(self):
        self.demo("doctor")
        self.demo("verify")
        self.demo("assets", "verify")
        cmd = self.demo("build", "smoke", "--dry-run")
        self.assertIn("--platform linux/amd64", cmd)
        self.assertIn("BASE=docker.io/library/busybox@sha256:", cmd)

    def test_missing_and_changed_asset(self):
        self.sandbox()
        world = next((self.repo / "assets/worlds").glob("*.world"))
        world.write_text("changed")
        self.demo("assets", "verify", error="asset checksum mismatch: assets/worlds/")
        world.unlink()
        self.demo("doctor", error="missing asset: assets/worlds/")

    def test_unpinned_images(self):
        (self.tmp / "smoke.yaml").write_text("image: docker.io/library/busybox:latest\n")
        self.demo("verify", "--release", self.tmp, error="expected image pinned")
        self.sandbox()
        (self.repo / "images/bases.lock.yaml").write_text("busybox: busybox:latest\n")
        self.demo("build", "smoke", "--dry-run", error="expected image pinned")

    def test_invalid_site(self):
        for values, message in [("viewer: {enabled: 'yes'}", "viewer.enabled"),
                                ("service: {port: 65536}", "service.port"),
                                ("image: anything", "invalid site"),
                                ("unknown: true", "invalid site")]:
            with self.subTest(values=values):
                (self.tmp / "smoke.yaml").write_text(values + "\n")
                self.demo("verify", "--site", self.tmp, error=message)

    def test_dependency_lock(self):
        self.sandbox()
        lock = self.repo / "charts/smoke/Chart.lock"
        lock.write_text(lock.read_text().replace("0.1.0", "0.2.0"))
        self.demo("doctor", error="chart dependency")

    def test_input_paths_and_checksums(self):
        self.sandbox()
        (self.repo / "images/smoke/index.html").write_text("drift")
        self.demo("build", "smoke", "--dry-run", error="build input checksum mismatch")
        (self.repo / "assets/manifest.yaml").write_text("../foo: bad\n")
        self.demo("assets", "verify", error="repository-relative path")

    def test_portable_defaults(self):
        forbidden = re.compile(
            r"/(?:Users|home|root|private/tmp)/|docs/validation/|(?:^|\s)~/|"
            r"\.apps\.|\.svc(?:[:./\s]|$)|quay\.io/(?:jianrzha|zhangj)|"
            r"zhang-test|ip-10-\d+|192\.168\.\d+\.\d+", re.I | re.M)
        for folder in ["assets", "charts", "components", "images", "pipelines",
                       "releases", "scenarios", "sites", "tools"]:
            for path in (ROOT / folder).rglob("*"):
                if path.is_file() and path.suffix not in {".pyc", ".tgz", ".jpg"} and "local" not in path.parts:
                    self.assertFalse(path.is_symlink(), path)
                    self.assertIsNone(forbidden.search(path.read_text()), path)


class ScenarioContracts(unittest.TestCase):
    def inputs(self, name):
        sample = yaml.safe_load((ROOT / "tests/fixtures.yaml").read_text())[name]
        functions = runpy.run_path(str(ROOT / "scenarios" / name / "audit.py"))
        good = sample["positive"]
        return functions, sample, good, good | sample["negative_override"]

    def test_patrol(self):
        funcs, sample, good, bad = self.inputs("hotel-patrol")
        self.assertEqual(funcs["audit"](good)["status"], "PASS")
        self.assertEqual(funcs["audit"](bad)["errors"], [sample["expected_error"]])

    def test_mat(self):
        funcs, sample, good, bad = self.inputs("hotel-mat")
        self.assertTrue(funcs["endpoint_result"](sample["summary"], [good])["passed"])
        self.assertFalse(funcs["endpoint_result"](sample["summary"], [bad])["passed"])

    def test_deck(self):
        funcs, sample, good, bad = self.inputs("warehouse-deck")
        funcs["check_federation"](good, sample["final_s"])
        with self.assertRaisesRegex(ValueError, sample["expected_error"]):
            funcs["check_federation"](bad, sample["final_s"])
