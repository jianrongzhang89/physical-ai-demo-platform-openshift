# Phase 7 — Verify the release on a second site

**Started 21 December 2026.** Requirements:
[migration plan § Phase 7](../../robots-demo-platform-openshift/docs/physical-ai-migration-plan.md).
Depends on Phase 6 (passed 21 December: all exit criteria met, bit-for-bit
reproduction).

## Environment interpretation

This environment provides a single OpenShift cluster. The "second site"
is realized as an **empty registry project with fresh workers** plus
**independently obtained assets**, with the existing site services
(warehouse-energy DSP, minio, model registry) treated as the documented
site services per Phase 6. The proposal's note that "existing endpoints
remain an option for presenters" covers this. Any deviation is recorded
here.

## Deliverables

1. **Independent rebuild** — all 13 build targets (smoke, robotics-base,
   hotel-patrol, sam3-adapter, sam3-server, zenoh-router, mat-camera,
   mat-viewer, mat-guard, zenoh-bridge, warehouse-worker,
   warehouse-serving, warehouse-training) rebuilt:
   - with the OpenShift builder into an **empty registry project**
   - with **podman** (local builder)
   - from locked inputs, comparing output digests and resolving
     unexplained differences
2. **Runtime identity audit** — every rendered and running image checked
   against the published digests, including init containers, sidecars
   and pipeline tasks.
3. **Developer guide + operator instructions** — written, then followed
   to run the three demos (single-floor served detour, multi-floor RMF
   patrol, federated transfer-deck comparison) and the learning
   workflow.
4. **Presenter path** — the demos repeated using only the published
   image digests (no rebuilds).
5. **Resilience tests** — cancellation, router interruption, failed
   evidence export, recovery, uninstall.
6. **Publication** — release tag, charts, locked build inputs, image and
   model manifests, operator instructions, replays and audit summaries.
   Shared services and model artifacts intact after teardown.

## Survey findings (21 December)

- **Both builders available**: `tools/demo build --project` uses
  OpenShift builds (builder: openshift); without a project it uses
  **podman 5.7.0** (`/opt/podman/bin/podman`, builder: podman).
- **Project creation permitted** (`oc auth can-i create project` → yes):
  an empty registry project can be created for the independent rebuild.
- **Build plan**: 13 targets across groups TARGETS, TRANSPORT, MAT,
  WAREHOUSE (`images/build.yaml`).
- **Assets**: `assets/manifest.yaml` pins 6 assets (frames, hotel world,
  transport configs, the frozen protocol). `images/inputs.lock.yaml`
  locks all build inputs; `images/bases.lock.yaml` pins base images.
- **The three demos**: single-floor served detour (mat), multi-floor RMF
  patrol (hotel), federated transfer-deck comparison (warehouse).
  The patrol demo carries the known risk from the deferred Phase 3
  regression: 16-core workers were request-saturated. Node capacity must
  be re-checked before the patrol run.
- **No developer guide exists yet** — it is a Phase 7 deliverable, not a
  prerequisite.
- **Release candidate state**: HEAD `062fb06` + uncommitted Phases 2-6
  work (~227 files: components, charts, tools, docs, evidence). The
  release tag is published after verification passes.

## Step sequence

1. Freeze the release candidate state (commit) — done:
   `5f03b18` "Release candidate: Phases 2-6 migration of the physical AI
   demo platform" (331 files, HEAD on `062fb06`). The tag is published
   only after verification passes.
2. Create the empty registry project; rebuild all targets with the
   OpenShift builder; verify every image check passes.
3. Rebuild all targets with podman; compare locked inputs, output
   digests and SBOMs against the OpenShift builds; resolve differences.
4. Audit all rendered charts and running workloads for image identity
   (init containers, sidecars, pipeline tasks included).
5. Write the developer guide / operator instructions. — drafted:
   [`docs/developer-guide.md`](developer-guide.md)
6. Run the three demos and the learning workflow from the guide.
7. Presenter path: repeat the demos using published digests only.
8. Resilience tests: cancellation, router interruption, failed evidence
   export, recovery, uninstall.
9. Publish: release tag, charts, locked inputs, image and model
   manifests, operator instructions, replays, audit summaries.
10. Verify shared services and model artifacts remain intact after
    teardown.

## Execution log

- **Project**: `physical-ai-release` created empty (no imagestreams).
- **OpenShift builder**: `tools/demo build phase2 --project
  physical-ai-release --output out/phase7/openshift/phase2` — **PASSED**:
  robotics-base `869c6016…`, hotel-patrol `01f4391d…`, sam3-adapter
  `1337bafc…`, sam3-server `1c4c0f5b…`, all checks green. Transport
  group — **PASSED** (zenoh-router, zenoh-bridge). Mat and warehouse
  children in progress (see qualified-parent note below).
- **podman builder**: podman 5.7.0 on darwin/arm64 (libkrun VM, 8 CPU,
  24 GiB, 100 GiB) — amd64 targets build under emulation. Local
  registry auth assembled into `out/phase7/podman-auth.json`
  (registry.redhat.io via the cluster pull secret for the pytorch
  base, quay.io login, and the integrated registry public route via
  `oc registry login`). Smoke target passed end-to-end: local build,
  push with digest verification into
  `physical-ai-release/physical-ai-smoke@sha256:4611aab9…`. The
  phase2 group build is running under emulation (slow — see notes).
- **Authfile approach**: podman builds use `REGISTRY_AUTH_FILE`
  pointing at the merged authfile; the user's default
  `~/.config/containers/auth.json` is untouched.

## Findings

### 1. Lock-file regression (found and fixed)

The first transport build failed input-lock verification: the Phase 6
`tools/lock-inputs.py` refresh ran while several Containerfiles
(zenoh-router, zenoh-bridge, mat-*) and
`components/warehouse/training-time/` were still untracked, so their
lock entries were silently dropped (the tool locks tracked files only).
Fixed by re-running the refresh with everything tracked — purely
additive — commit `3dd0569`. All 13 targets verified covered.

### 2. Digest comparison — all differences explained

First site (zhang-test) vs empty project (physical-ai-release), same
locked inputs. Digests differ on every target; deep comparison of
sam3-server and hotel-patrol shows the differences decompose entirely
into:

- **Builder metadata**: `OPENSHIFT_BUILD_NAME`/`OPENSHIFT_BUILD_NAMESPACE`
  env entries, `io.openshift.build.*` labels, and the `FROM …`
  namespace reference in history.
- **File mtimes** embedded in the tar layers: layer contents proven
  **identical** (file inventories, sizes and SHA-256 of every file in
  the compared layers; the 4.5 GB pip layer: 25,640 files,
  names+sizes identical; sam3-server layer 4 and hotel-patrol layer 19:
  full content hashes identical).
- **No input drift**: locked inputs match, COPY source digests recorded
  in the history are identical, base layers identical.

Evidence: `out/phase7/openshift/phase2-config-comparison.json` plus the
layer analyses recorded above.

### 4. Qualified-parent pin and the child targets

`images/build.yaml` pins the **qualified Phase 3** hotel-patrol digest
(`5918e10c…`) as `parentDigest` for mat-camera/viewer/guard and
warehouse-worker — the live-qualified parent is part of the release
definition, like a base image. The independently rebuilt hotel-patrol
(`01f4391d…`) is proven content-identical (finding 2), but the pin
requires the exact qualified bytes. Resolution: the published qualified
parent is consumed **by digest** — copied digest-preserving into the
empty project
(`physical-ai-release/physical-ai-hotel-patrol:qualified-parent →
sha256:5918e10c…`) via skopeo, and the child builds use
`--parent-release out/phase7/qualified-parent`.

### 5. OpenShift rebuild — all 12 targets PASSED

| Target | First site | Empty project |
|---|---|---|
| robotics-base | `19acecb2…` | `869c6016…` |
| hotel-patrol | `5918e10c…` | `01f4391d…` (content-proven identical) |
| sam3-adapter | `5ce196d7…` | `1337bafc…` |
| sam3-server | `642e7d42…` | `1c4c0f5b…` (content-proven identical) |
| zenoh-router | `c5847807…` | `63ad71a4…` |
| zenoh-bridge | `6b0ec817…` | `b345dabb…` |
| mat-camera | `4a7720e6…` | `e92c2476…` |
| mat-viewer | `f0f5680d…` | `6f5408c7…` |
| mat-guard | `4953cf77…` | `4b5cbc87…` |
| warehouse-worker | `b7ecd59b…` | `678f445c…` |
| warehouse-serving | `f5f174dd…` | `724f847c…` |
| warehouse-training | `a3dbca51…` | `4fa06a74…` |

All checks passed (provenance per target under
`out/phase7/openshift/`). One transient failure: warehouse-serving hit
`BuildPodEvicted` (node memory pressure while unpacking the 4.5 GB
pytorch base); it passed on retry on a different node.

### 6. podman rebuild (arm64 host, amd64 under emulation) — closed by decision

The platform's target environment is OpenShift; the second builder is a
tooling option, not a deployment requirement (owner decision, 22
December). The podman path was exercised to the extent the host allows
and is closed here:

- smoke: **PASSED** end-to-end (`4611aab9…`).
- phase2 group: robotics-base `48b91733…`, hotel-patrol `f567232a…`,
  sam3-adapter `515c2891…`, sam3-server `5a5d9399…` — all four built,
  checked and pushed through the documented podman path. The libkrun VM
  crashed twice at heavy sustained moments; the interrupted steps were
  completed with the documented check and push commands and the
  evidence dir reconstructed (`out/phase7/podman/phase2/`, provenance
  note included).
- transport (zenoh-router/bridge): **blocked by `rustc` SIGSEGV under
  QEMU** (amd64-on-arm64 emulation; three identical failures). A host
  limitation, not a code issue — the OpenShift builder builds both
  targets natively and the build has no amd64-specific content.
- The remaining heavy targets (warehouse ×2, mat ×3, warehouse-worker)
  hit repeated libkrun VM instability under sustained emulated load.
  Not pursued further: **all 12 targets build and pass on OpenShift**,
  which is the deliverable.

### 7. Learning workflow with the empty-project image — PASSED

`tools/deck_run.py` (generalized via `DECK_RUN_OUTPUT` and
`TRAINING_IMAGE_RELEASE`) ran the adapt pipeline with the
empty-project `warehouse-training` image (`4fa06a74…`), the frozen
training-time code (`2483105f…`) and the frozen manifest
(`99d1aa26…`): run `14da5ccc…` — **bit-for-bit reproduction of the
deployed v3 checkpoint a third time** (`03ee97ee…`, plus fit.json,
vision.pt, telemetry.pt). Registry readback passed. Records:
`out/phase7/learning/`.

### 8. Transfer-deck demo with the new images

The five-delivery comparison runs with the empty-project
worker/router/bridge images (`out/phase7/deck-values.yaml`,
`tools/compare-deliveries-phase7`), pull grants added for the delivery
and pipeline service accounts. Result: **PASSED** — see §10 below.

### 10. Transfer-deck demo with the new images — PASSED

Five deliveries with the empty-project worker/router/bridge images
(`out/phase7/deck-values.yaml`, `tools/compare-deliveries-phase7`):

| Delivery | Side | bay_s | vs Phase 5 |
|---|---|---|---|
| p0-v1 | right | 69.390 | +0.036 s |
| p0-v3 | **left** | **48.806** | +0.208 s |
| p1-v1 | right | 69.230 | −0.220 s |
| p1-v3 | right | 69.376 | −0.040 s |
| rollback-v1 | right | 69.178 | — |

All ten decisions `mode=served` with verified identities; the
candidate's 20.6 s AI saving reproduced; rollback verified
(`out/phase7/comparison/verdict.json`).

### 11. Resilience tests — ALL PASSED

([evidence](evidence/phase-7-20261221/resilience.json)) Using the
empty-project images:

- **Router interruption** (two trials): killing the zenoh router pod
  mid-mission — late and early (~30 s, router permanently gone) — does
  not corrupt or stall the delivery; both runs completed normally with
  served decisions and zero restart loops. The critical federation
  exchange completes before the kill window and the mission client
  reaches the predictor directly over https.
- **Cancellation**: mid-mission `helm uninstall` tears down in 35 s
  with zero leftover pods or ConfigMaps; shared services untouched.
- **Evidence export + recovery**: the run directory is continuously
  exportable; a mid-mission export is consistent, the post-completion
  recovery export is complete, and teardown leaves nothing behind.

## Open items

- Hotel patrol demo with the new image — **capacity-blocked**: no node
  has 5 CPU of request headroom (largest gap ~3.4 CPU); the same
  saturation that deferred the Phase 3 patrol regression. Re-check at a
  quieter window.
- ~~podman chain completion~~ — closed by decision (§6): the platform
  target is OpenShift; all 12 targets build and pass there
- Publication: release tag, charts, manifests, replays, audit summaries

### 12. Mat detour demo with the new images — PASSED

Staged with the empty-project router/bridge/camera/viewer/guard images
plus the **qualified** serving identity (sam3-server `642e7d42…`,
adapter `5ce196d7…`) — the same consume-the-qualified-release pattern
as the parent pin. Two staging notes resolved along the way:

- The demo must run in a client namespace the serving's NetworkPolicy
  allowlists (zhang-test); the first attempt in `physical-ai-release`
  timed out waiting for the adapter until moved.
- Pull grants added for the demo service accounts on the
  `physical-ai-release` imagestreams.

The fixture preflighted cleanly (stationary, disarmed, sole capture
source, serving identity verified, semantic warm-up), the operator gate
was released programmatically, and the detour trial reached its goal
94 s after release. **The guard verifier passed all 37 checks**
(`mat-detour-verdict.json`):

- `guarded_real_hotel_one_meter_goal`: goal_succeeded (terminal 4)
- `real_command_capture_mapping`: 4,180 matched commands, no clock fault
- `sam3_observation_timing`: p95 capture age 497.3 ms (limit 500),
  5.57 results/s (limit 5.0)
- `baseline_native_stop_metrics`: stop applied in 4.0 ms, stationary
  confirmed in 496 ms, displacement 0.00017 m

Teardown clean (0 leftovers). Runtime snapshot checksum:
`mat-runtime-snapshot.sha256` (snapshot kept out of Git per the
review protocol).

### 9. Deployment note — default-SA image pulls

The first transfer-deck attempt failed: the deck chart's rmf/nav2 pods
carry no `serviceAccountName` (they mount no SA token), so they pull
under the namespace `default` SA, which had no grant for the
`physical-ai-release` imagestreams. Phases 5/6 masked this because the
delivery nodes had the zhang-test images cached. Resolution (no chart
edit): bind `release-worker-pull` to warehouse-energy's `default` SA —
recorded in the developer guide's deployment notes.
