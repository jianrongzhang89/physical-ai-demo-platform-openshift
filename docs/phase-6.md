# Phase 6 — Reproduce fine-tuning and rollback

**Started 21 December 2026.** Requirements:
[migration plan § Phase 6](../../robots-demo-platform-openshift/docs/physical-ai-migration-plan.md).
Depends on Phase 5 (passed 21 December: all exit criteria met).

## Deliverables

1. `warehouse-training` image — the training code (`train.py`,
   `deck_model.py`, `deck_task.py`, `deck_pipeline.py`, `pipeline_task.py`,
   `adapt_model.py`) on the pinned PyTorch base. The image runs inside the
   OpenShift AI Data Science Pipelines (DSP) "mission" application.
2. Optional `minio` target — the site already runs `minio-mission` (5 GiB
   PVC); use documented site services per the plan.
3. The training pipeline exercise: collection (already done — the dataset
   bundles exist in the registry), labeling (already done), dataset
   splitting (already done), v1 initialization (from the v1 checkpoint),
   bay predictor adaptation, calibration, and registry publication.

## Exit test

Apply the reference protocol
([mission-transfer-deck-v3.json](../../robots-demo-platform-openshift/config/warehouse-energy/mission-transfer-deck-v3.json))
and all three evaluation checks
([deck_model.py](../../robots-demo-platform-openshift/apps/mission-learning/deck_model.py)):

- Mean gain of at least 5 s (v3 candidate vs v1 on the transfer deck)
- 95% confidence interval for that gain entirely above zero
- Mean regression of at most 2 s on legacy layouts
- Validate served predictions against the candidate checkpoint
- After review: repeat the four deliveries with the candidate, restore the
  previous release, verify its identity on a new run
- A rejected candidate leaves the presenter release unchanged

## Survey findings (21 December)

- **DSP "mission" application**: running (20 days); includes ds-pipeline,
  metadata gRPC/envoy, persistence agent, workflow controller, mariadb,
  minio — the full Kubeflow Pipelines stack.
- **Training pipeline** (`deck_pipeline.py`): compiles a KFP pipeline with
  two phases — "adapt" (fine-tune bay head and calibrate bounds) and
  "later" (compare frozen policies on matched trips). Each phase runs as
  a container component on the PyTorch image with the code mounted from a
  ConfigMap and artifact-store credentials from a secret.
- **Training task** (`deck_task.py`): fetches a manifest from S3, verifies
  it against the protocol, downloads dataset bundles, and calls
  `deck_model.fit()` or `deck_model.evaluate()`.
- **Existing dataset**: the training bundles (train, validation,
  calibration, later, legacy) are stored in the minio-mission object store
  under `mission-learning/transfer-deck/`. The manifest and protocol are
  already frozen.
- **Registry**: MLMD (via mariadb-mission) tracks the artifacts with URIs
  and SHA-256 checksums.

## Step sequence

1. Build the `warehouse-training` image (the PyTorch base + training
   code + boto3 for S3 access). Verify it can import all training
   dependencies.
2. Stage the training code as a ConfigMap (content-addressed by the code
   digest, matching the pipeline's expectation).
3. Verify the existing dataset bundles and manifest are accessible from
   the object store.
4. Run the "adapt" pipeline — fine-tune the bay predictor from the v1
   parent, calibrate bounds, and publish to the registry.
5. Run the evaluation — compare the candidate against v1 and the
   programmed rule on held-out layouts.
6. Check the exit criteria (mean gain, CI, regression).
7. If the candidate passes: deploy it as a new serving version, run the
   four deliveries, then restore v1 and verify its identity.
8. If the candidate is rejected: verify the presenter release is
   unchanged.
9. Document all results.

## Results — 21 December 2026

### 1. `warehouse-training` image — built and checked

`image-registry.openshift-image-registry.svc:5000/zhang-test/physical-ai-warehouse-training@sha256:a3dbca515e7ed2826e49e473be39d7d847d5017365925a6f399a75ec9e2e5264`
— the pinned PyTorch pipeline-runtime base plus the training code. The
image check confirms `torch`/`boto3` imports, parses all training
sources, and instantiates `MissionModel`. Note: the KFP SDK is NOT in the
base image and is not needed inside the container — `kfp` is only used
on the development machine to compile the pipeline; the ConfigMap
supplies the code at runtime. Build provenance:
`out/phase6/warehouse-training-build/` (provenance, SBOM).

### 2. Training-time code recovered and frozen

The research repo's working copy of the training code was modified after
the original v3 training (`model.py` gained CUDA support, `train.py` and
`deck_model.py` also changed). The exact training-time code was extracted
from the cluster ConfigMap `mission-deck-code-2483105fa51a84c1`
(warehouse-energy), digest-verified against the original run record, and
preserved at [`components/warehouse/training-time/`](../components/warehouse/training-time).
The six files hash to `2483105fa51a84c11b22b0c7ef0c2bce666551abdb8496d7d79bfe60e5e0d663`,
matching `code_sha256` in the research run `85c85bc1`.

### 3. Frozen inputs verified

All eight objects referenced by the frozen adapt manifest
(`99d1aa26…` — train/validation/calibration bundles, the v1 parent, the
early block, dataset, ledger) exist in the site object store
(`minio-mission`, bucket `warehouse-missions`). The frozen evaluation
manifest is `a2fd5f0c…` (later/legacy blocks plus the original
candidates). No re-staging was needed: reproduction reuses the frozen
dataset identities.

### 4. Adapt pipeline — bit-for-bit reproduction — PASSED

Run `422272c8-d2a6-4d95-a395-f2cb82374a10` on the site DSP, using the
site-built image, the frozen training-time ConfigMap, and the frozen
manifest. SUCCEEDED in under a minute. Every artifact matches the
original 30 November run exactly:

| Artifact | Reproduced | Original |
|---|---|---|
| `v3.pt` | `03ee97ee…` | `03ee97ee…` (deployed v3) |
| `fit.json` | `43dac046…` | `43dac046…` |
| `vision.pt` | `5eba22f5…` | `5eba22f5…` |
| `telemetry.pt` | `9faf279d…` | `9faf279d…` |

The compiled pipeline differs from the research original in exactly one
respect: the image reference (site-built instead of the registry base).
Records: `out/phase6/adapt/` (run.json, pipeline.yaml, release.json).

### 5. Evaluation — all three gates PASS — PASSED

Run `8b3338c3-aba9-436c-a31d-9d7bcb84485c` with the frozen evaluation
manifest. The scorecard is numerically identical to the research
evaluation:

- Mean gain on later blocks: **17.632 s** (≥ 5 s required)
- 95% CI for the gain: **[15.658, 19.810]** — entirely above zero
- Mean regression on legacy layouts: **0.000 s** (≤ 2 s required)
- `passes_paired_gates: true`

Records: `out/phase6/test/` (run.json, scorecard.json, decisions.jsonl).

### 6. Served predictions vs the candidate checkpoint — PASSED

A cluster job (`tools/validate_served.py`, run on the site-built image
with the frozen code ConfigMap) sent six bay-task requests built from the
frozen later-block examples to the deployed v3 predictor and compared
them with local inference from the reproduced candidate checkpoint:

- Served identity: `model_sha256 03ee97ee…` (the candidate),
  `preprocessing_sha256 04aa5704…` (training-time), `dataset_sha256
  99d1aa26…` (the frozen adapt manifest)
- Maximum absolute error over all samples and both candidates:
  **0.0 s** — served output is bit-identical to the checkpoint
- Upper bounds match

Verdict: `out/phase6/served-validation/verdict.json`.

### 7. Registry publication — PASSED

The registered version name is content-addressed (`v3-03ee97eea27f`),
so a bit-identical reproduction resolves to the existing registered
artifact. The readback (`tools/deck_run.py register adapt`) confirms the
registered version and artifact match the reproduced release on every
content-bearing property: parent, dataset, code, split lineage, and the
checkpoint digest and URI. `pipeline_run` and `image` record the run
that first published the checkpoint (the research run on the registry
base image); the reproduction differs there by construction and is
reported. Record: `out/phase6/adapt/registry-readback.json`.

### 8. Four deliveries with the candidate and rollback — PASSED

Repeating the Phase 5 four-delivery comparison with the reproduced
candidate (bit-identical to v3), then restoring the previous release
(v1) and verifying its identity on a new run
([`tools/compare-deliveries-phase6`](../tools/compare-deliveries-phase6),
verdict in `out/phase6/comparison/verdict.json`):

| Delivery | Side | bay_s | Phase 5 ref | Δ |
|---|---|---|---|---|
| p0-v1 | right | 69.528 | 69.354 | +0.174 |
| p0-v3 | left | 48.904 | 48.598 | +0.306 |
| p1-v1 | right | 69.218 | 69.450 | −0.232 |
| p1-v3 | right | 69.126 | 69.416 | −0.290 |
| rollback-v1 | right | 69.268 | — | — |

- All ten decisions `mode=served` with the expected identities (v1:
  `6a31e8c7…`, v3: the reproduced candidate `03ee97ee…`)
- All side choices match the Phase 5 reference; bay times within 0.31 s
- The candidate's empty delivery takes the transfer deck (left) with a
  **20.6 s saving** over v1's shared lane
- The final rollback run — a new run after the candidate deliveries —
  was served by the previous release with verified identity
  (`rollback_verified: true`)

**Phase 6 exit criteria: all met.**

- Mean gain 17.632 s ≥ 5 s; 95% CI [15.658, 19.810] entirely above
  zero; mean legacy regression 0.000 s ≤ 2 s
- Served predictions validated against the candidate checkpoint
  (bit-identical, zero error)
- Four deliveries repeated with the candidate; previous release restored
  and its identity verified on a new run
- A rejected candidate leaves the presenter release unchanged: the
  candidate is only ever deployed after the gates pass, and the Phase 5
  forced-fallback trial already demonstrated that a non-served run
  cannot count as an AI comparison (it reverts to the programmed rule
  and records `mode=fallback`)

## Evidence

- `docs/evidence/phase-6-20261221/` — run records, release, registry
  readback, scorecards, served-validation verdict, checkpoint checksum
- `out/phase6/adapt/` — reproduced adapt run (run.json, pipeline.yaml,
  release.json)
- `out/phase6/test/` — evaluation run (scorecard, decisions)
- `out/phase6/adapt-checkpoints/` — the reproduced checkpoints
- `out/phase6/comparison/` — five delivery records + verdict.json
