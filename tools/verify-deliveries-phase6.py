#!/usr/bin/env python3
"""Verify the Phase 6 comparison deliveries and the rollback run.

Checks every delivery folder under out/phase6/comparison:
- every recorded decision is mode=served (not fallback)
- the served identity matches the pinned checkpoint for that delivery
  (v1: 6a31e8c7..., v3: 03ee97ee... — the reproduced candidate)
- outcomes agree with the Phase 5 reference comparison (side choice and
  bay times within a tolerance)
- the final rollback-v1 run (a new run after the candidate deliveries)
  was served by the previous release (v1)
"""
import json
import sys
from pathlib import Path

IDENTITIES = {
    "v1": dict(
        model_sha256="6a31e8c79a0007358e8b4632b0251edcf37a5a4d1d07bba6c752c3cdea0fb897",
        version="v1-6a31e8c79a00",
    ),
    "v3": dict(
        model_sha256="03ee97eea27f9bd3b00af806e758e17b5fa70b3fbc1ddd247ee71c655bd6e621",
        version="v3-03ee97eea27f",
    ),
}
TOLERANCE_S = 3.0


def main():
    root = Path(__file__).resolve().parents[1]
    out = root / "out/phase6/comparison"
    ref = root / "out/phase5/comparison"
    folders = ["p0-v1", "p0-v3", "p1-v1", "p1-v3", "rollback-v1"]
    failures = []
    report = {}

    for folder in folders:
        outcome_file = out / folder / "outcome.json"
        if not outcome_file.exists():
            failures.append(f"{folder}: missing outcome.json")
            continue
        outcome = json.loads(outcome_file.read_text())
        decisions = json.loads((out / folder / "decisions.json").read_text())
        version = "v1" if folder.endswith("-v1") else "v3"
        expected = IDENTITIES[version]

        entry = dict(version=version, side=outcome["side"], bay_s=outcome["bay_s"],
                     delivery_s=outcome["delivery_s"], decisions={})
        for task, row in decisions.items():
            ok_mode = row["mode"] == "served"
            ok_identity = row.get("identity", {}).get("model_sha256") == expected["model_sha256"] and \
                row.get("identity", {}).get("version") == expected["version"]
            entry["decisions"][task] = dict(mode=row["mode"], identity_ok=ok_identity,
                                            latency_ms=row["latency_ms"])
            if not ok_mode:
                failures.append(f"{folder}/{task}: mode={row['mode']} (expected served)")
            if not ok_identity:
                failures.append(f"{folder}/{task}: identity mismatch")

        if folder != "rollback-v1":
            ref_outcome = json.loads((ref / folder / "outcome.json").read_text())
            same_side = outcome["side"] == ref_outcome["side"]
            delta = outcome["bay_s"] - ref_outcome["bay_s"]
            entry["reference"] = dict(side=ref_outcome["side"], bay_s=ref_outcome["bay_s"],
                                      same_side=same_side, delta_bay_s=delta)
            if not same_side:
                failures.append(f"{folder}: side {outcome['side']} differs from Phase 5 {ref_outcome['side']}")
            if abs(delta) > TOLERANCE_S:
                failures.append(f"{folder}: bay_s differs from Phase 5 by {delta:.3f}s")
        else:
            entry["rollback_verified"] = all(
                d["identity_ok"] for d in entry["decisions"].values()
            ) and all(d["mode"] == "served" for d in entry["decisions"].values())
            if not entry["rollback_verified"]:
                failures.append("rollback-v1: previous release identity not verified on the new run")
        report[folder] = entry

    verdict = dict(passed=not failures, failures=failures, deliveries=report)
    print(json.dumps(verdict, indent=2, allow_nan=False))
    (root / "out/phase6/comparison/verdict.json").write_text(
        json.dumps(verdict, indent=2, allow_nan=False) + "\n"
    )
    if failures:
        sys.exit(1)


if __name__ == "__main__":
    main()
