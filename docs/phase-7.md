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

1. Freeze the release candidate state (commit) — decision pending.
2. Create the empty registry project; rebuild all targets with the
   OpenShift builder; verify every image check passes.
3. Rebuild all targets with podman; compare locked inputs, output
   digests and SBOMs against the OpenShift builds; resolve differences.
4. Audit all rendered charts and running workloads for image identity
   (init containers, sidecars, pipeline tasks included).
5. Write the developer guide / operator instructions.
6. Run the three demos and the learning workflow from the guide.
7. Presenter path: repeat the demos using published digests only.
8. Resilience tests: cancellation, router interruption, failed evidence
   export, recovery, uninstall.
9. Publish: release tag, charts, locked inputs, image and model
   manifests, operator instructions, replays, audit summaries.
10. Verify shared services and model artifacts remain intact after
    teardown.
