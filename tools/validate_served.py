"""Validate served predictions against the reproduced candidate checkpoint (Phase 6).

Runs inside the cluster on the site warehouse-training image with the frozen
training-time code mounted at /opt/mission. Downloads the reproduced v3
candidate and the frozen later-block evaluation bundle from the site object
store, sends bay-task prediction requests to the deployed v3 predictor, and
requires the served identities and seconds to match local inference from the
candidate checkpoint. Prints a JSON verdict.
"""
import base64
import gzip
import hashlib
import io
import json
import ssl
import sys
import urllib.request
import uuid
import zipfile
from pathlib import Path

import boto3
import torch

sys.path.insert(0, "/opt/mission")
from model import MissionModel, preprocess  # training-time

BUCKET = "warehouse-missions"
ENDPOINT = "https://warehouse-mission-v3-predictor.warehouse-energy.svc:8443/v1/models/warehouse-mission-v3:predict"
ACCOUNT = Path("/var/run/secrets/kubernetes.io/serviceaccount")
CANDIDATE = "03ee97eea27f9bd3b00af806e758e17b5fa70b3fbc1ddd247ee71c655bd6e621"
V3_KEY = f"mission-learning/transfer-deck/artifacts/{CANDIDATE}/v3.pt"
LATER_KEY = "mission-learning/transfer-deck/inputs/86fb06ea7d61dce1647e2e0f5ae11d0d9094c8a658acebf96d8da22c32f149b8/later.zip"
ADAPT_DATASET = "99d1aa26b4d96e0f3ec5ab134e0245333d147d5ea0a31222175e8d28db0a13e9"
SAMPLES = 6
TOLERANCE_S = 1e-4


def mirror(points):
    """A second, geometrically distinct candidate: 0.5 m further along the lane."""
    return [[x, y + 0.5] for x, y in points]


def main():
    work = Path("/tmp/work")
    work.mkdir(parents=True)
    store = boto3.client(
        "s3", endpoint_url="http://minio-mission.warehouse-energy.svc:9000", region_name="us-east-1"
    )
    store.download_file(BUCKET, V3_KEY, str(work / "v3.pt"))
    got = hashlib.sha256((work / "v3.pt").read_bytes()).hexdigest()
    if got != CANDIDATE:
        raise SystemExit("candidate digest mismatch: " + got)
    store.download_file(BUCKET, LATER_KEY, str(work / "later.zip"))

    torch.set_num_threads(2)
    saved = torch.load(work / "v3.pt", weights_only=True, map_location="cpu")
    model = MissionModel().eval()
    model.load_state_dict(saved["state_dict"])
    upper_offset = saved["bounds"]["bay"]["upper_offset_s"]

    token = (ACCOUNT / "token").read_text().strip()
    context = ssl.create_default_context(cafile=str(ACCOUNT / "service-ca.crt"))

    verdict = dict(candidate_sha256=CANDIDATE, samples=[], checks={})
    with zipfile.ZipFile(work / "later.zip") as z:
        rows = [
            r
            for r in map(json.loads, z.read("examples.jsonl").splitlines())
            if r["metadata"]["task"] == "bay"
        ]
        step = max(1, len(rows) // SAMPLES)
        for row in rows[::step][:SAMPLES]:
            obs = row["inputs"]
            candidates = {
                "left": dict(candidate_waypoints_xy_m=obs["candidate_waypoints_xy_m"]),
                "right": dict(candidate_waypoints_xy_m=mirror(obs["candidate_waypoints_xy_m"])),
            }
            pixels = {f["file"]: base64.b64encode(z.read(f["file"])).decode() for f in obs["frames"]}
            rid = uuid.uuid4().hex
            body = gzip.compress(
                json.dumps(
                    dict(task="bay", observation=obs, candidates=candidates, request_id=rid, pixels=pixels),
                    allow_nan=False,
                ).encode(),
                compresslevel=1,
            )
            request = urllib.request.Request(
                ENDPOINT,
                data=body,
                headers={
                    "Content-Type": "application/json",
                    "Content-Encoding": "gzip",
                    "Authorization": "Bearer " + token,
                },
            )
            try:
                with urllib.request.urlopen(request, context=context, timeout=30) as response:
                    served = json.loads(response.read(1 << 22))
            except urllib.error.HTTPError as exc:
                body = exc.read(4096).decode(errors="replace")
                raise SystemExit(f"served rejected request (HTTP {exc.code}): {body}")
            if served["request_id"] != rid or served["cutoff_s"] != obs["cutoff_s"]:
                raise SystemExit("served response failed request echo")
            local = {}
            with torch.inference_mode():
                for name in ("left", "right"):
                    x, state = preprocess("bay", dict(obs, **candidates[name]), z.read)
                    seconds = model("bay", x[None], state[None]).item()
                    local[name] = dict(seconds=seconds, upper_s=seconds + upper_offset)
            sample = dict(
                group=row["metadata"]["group"],
                side=row["metadata"]["side"],
                identity=served["identity"],
                max_abs_error_s=max(
                    abs(served["predictions"][n]["seconds"] - local[n]["seconds"]) for n in local
                ),
                upper_match=all(
                    abs(served["predictions"][n]["upper_s"] - local[n]["upper_s"]) <= TOLERANCE_S
                    for n in local
                ),
            )
            verdict["samples"].append(sample)

    verdict["checks"]["identity_model"] = all(
        s["identity"]["model_sha256"] == CANDIDATE for s in verdict["samples"]
    )
    verdict["checks"]["identity_preprocessing"] = all(
        s["identity"]["preprocessing_sha256"]
        == "04aa570473fe569d24adc8ad10ab1032321c68fed3be56687cd2c4ec03963833"
        for s in verdict["samples"]
    )
    verdict["checks"]["identity_dataset"] = all(
        s["identity"]["dataset_sha256"] == ADAPT_DATASET for s in verdict["samples"]
    )
    verdict["checks"]["seconds_match"] = all(
        s["max_abs_error_s"] <= TOLERANCE_S for s in verdict["samples"]
    )
    verdict["checks"]["upper_match"] = all(s["upper_match"] for s in verdict["samples"])
    verdict["passed"] = all(verdict["checks"].values())
    print(json.dumps(verdict, indent=2, allow_nan=False))
    if not verdict["passed"]:
        raise SystemExit("served predictions differ from the candidate checkpoint")


if __name__ == "__main__":
    main()
