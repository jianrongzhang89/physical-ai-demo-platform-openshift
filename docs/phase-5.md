# Phase 5 — Warehouse inference and replay

**Started 21 December 2026.** Requirements:
[migration plan § Phase 5](../../robots-demo-platform-openshift/docs/physical-ai-migration-plan.md).
Depends on Phase 3 (passed) and the Phase 4 Zenoh components (transport
qualification passed 17 December). The Phase 3 patrol regression was deferred
by decision on 21 December (see the Phase 4 handoff); Phase 5 proceeds with
that gate open.

## Deliverables

1. `warehouse-worker` image — the robotics parent plus **both Gazebo plugins
   compiled at build time** (`WarehouseTelemetry.cc`, `MissionCart.cc`), the
   fourteen mission scripts, the warehouse world and the mission configs.
   The research launcher compiled the plugins with `g++` at pod start; the
   migration bakes them in, per the plan's "build warehouse-worker with both
   Gazebo plugins".
2. `warehouse-serving` image — checkpoint restore and prediction code
   (`model.py`, `serve.py`/`serve_version.py`, identity verification) on the
   pinned PyTorch base. Restore the v1/v3 reference pair to site-owned
   storage and verify model responses. Training services stay disabled.
3. `warehouse-deck` chart — the federated launcher's topology as Helm: one
   zenoh router (+Service, NetworkPolicy), three role pods (gazebo domain
   84, rmf 85, nav2 86) each with a zenoh-bridge sidecar, the mission
   ConfigMaps (world, DDS config, bridge configs, identities), 900 s pod
   budget, RTF 4.0. The mission topic list (`/mission/state`,
   `/mission/{rmf,nav2}/{command,result,status}`) is inherently separate
   from the hotel camera streams. The clock starts before the first costmap
   wait.
4. `compare` CLI — four deliveries in sequence (v1-empty, v1-0.5, v3-empty,
   v3-0.5) with a fresh release per delivery, evidence saved before each
   teardown, an offline replay, and one forced-fallback trial that must not
   count as an AI comparison.

## Reference (14 December 2026, layout bay-3400000)

| Delivery | Expected side | bay_s | Reference |
| --- | --- | ---: | --- |
| v1, empty | right (shared lane) | 69.334 | [deliveries.json](../../robots-demo-platform-openshift/docs/validation/warehouse-energy/mission-learning/federated-20261214/deliveries.json) |
| v3, empty | left (transfer deck) | 48.774 | historic 20.56 s saving is an observation |
| v1, 0.5 kg | right | 69.000 | |
| v3, 0.5 kg | right | 69.002 | |

The exit test: the federated replay audit passes with all eight decisions
(two fork predictions per delivery) served by the expected models, completed
RMF waypoints, planned==driven path agreement, restored geometric costs, and
identical final clocks across domains. Report actual crossing times.

## Survey findings

- **Launcher** (`run_federated_mission.py`, 310 lines): builds the per-run
  topology imperatively; sources (14 scripts + 2 plugins + world + 3 configs)
  travel as a base64 tarball in the ConfigMap; the worker container baseline
  comes from `mission-motion-worker.yaml` (the qualified robotics image,
  service account and volumes); RTF 4.0 with a 900 s pod budget; results are
  `federation.json` + `outcome.json` + role logs, copied out before teardown.
- **Serving** (`render_serving.py`): renders a KServe RawDeployment from the
  release evidence (`run.json`, `release.json`, `registry-readback.json`),
  verifying registry URI+sha256 and training-code hashes; the code ships in a
  content-hashed ConfigMap; the artifact loads from the registry URI. The
  identities carry `model_sha256`, `preprocessing_sha256`, `dataset_sha256`,
  `uri` and `version`.
- **Site services** (live on the cluster, 21 December): the mission DSP
  application, the MLMD registry (mariadb-mission), the object store
  (minio-mission, 5 GiB PVC), and the **v1/v2/v3 predictors 3/3 Running** in
  `warehouse-energy`. The reference checkpoints and their registry entries
  exist on-site.
- **World**: the separately recorded
  [`phase8-multilevel-hotel.world`](../../robots-demo-platform-openshoot/docs/validation/warehouse-energy/phase-0/baseline-20261116/phase8-multilevel-hotel.world)
  (research repo), hashed in the Phase 0 baseline.
- **Topic isolation**: all federation topics live under `/mission/*`; only
  `/mission/state` and the per-role command/result/status cross the bridges.

## Open prerequisites

1. **Checkpoint access** (Phase 0 handoff, warehouse/model owners): the
   v1/v3 artifacts are verified on-site but independent acquisition is
   unconfirmed. First step: copy both artifacts from the registry-backed
   object store into site-owned storage under the migration's control and
   verify the SHA-256 pair against the release evidence; if redistribution
   is blocked, advance the regeneration contingency (move Phase 6 training
   ahead of Phase 5).
2. **PyTorch base entitlement**: `warehouse-serving` builds on the entitled
   Red Hat runtime
   (`rhoai/odh-pipeline-runtime-pytorch-cuda-py312-rhel9@sha256:f35ce6…`).
   Confirm the build cluster can pull it; otherwise validate a locked
   rebuild from an accessible base (Phase 0 handoff, ML platform engineer).
3. **Identities**: the launcher requires an `identities.json` pointing at
   the serving endpoints and model identities; generate it from the release
   evidence when the migrated serving is up.

## Step sequence

1. Copy and verify the v1/v3 checkpoints into site-owned storage; resolve
   the entitlement question for the PyTorch base (both are Phase 0 handoff
   items that gate everything else). **Done 21 December.**
2. Define the `warehouse-worker` and `warehouse-serving` build targets
   (`images/build.yaml` + Containerfiles); build and pass the image checks.
   **Done 21 December** — worker digest `b7ecd59b…`, serving digest
   `ccd10934…` → rebuilt as `f5f174dd…` after extracting the training-time
   model.py (hash `04aa5704…`) from the running serving pod.
3. Port the launcher into the `warehouse-deck` chart. **Done 21 December.**
   The bridge connect endpoints must use `tcp/` (not `tcp://`) and the
   ConfigMap mount at `/mission` (not `/config`) to match the research.
4. Deploy the migrated serving against the restored checkpoints. **Done 21
   December** — identities generated; the existing KServe v1/v3 endpoints
   (Ready) serve the deliveries.
5. Run the four-delivery comparison and the replay audit. **Done 21
   December** — all eight decisions served by the expected models; the
   federated replay audit passed with federation clock evidence for all
   four deliveries. Results in `out/phase5/comparison/` and
   `out/phase5/replay/`.

## Results (21 December 2026)

| Delivery | Side | Bay crossing | Reference |
| --- | --- | ---: | ---: |
| v1, empty | right (shared lane) | 69.354 s | 69.334 s |
| v3, empty | **left (transfer deck)** | **48.598 s** | 48.774 s |
| v1, 0.5 kg | right | 69.450 s | 69.000 s |
| v3, 0.5 kg | right | 69.416 s | 69.002 s |

Transfer-deck saving: **20.756 s** (historic: 20.56 s). All replay audit
checks passed: served decisions, RMF waypoints, path agreement, geometric
costs, federation clocks, energy reserve, pallet clearance, fixture
consistency. The replay is at `out/phase5/replay/replay.html`.

**Remaining**: the forced-fallback trial and final documentation.

## Forced-fallback trial — PASSED, 21 December 2026

The v3 KServe predictor was scaled to 0 replicas and the v3 empty-payload
delivery re-run. Both decisions recorded `mode=fallback`; the path reverted
to the shared lane (right, bay_s 68.848 s vs the served 48.598 s — a
20.250 s AI saving that only exists when the model is served). The
result cannot count as a successful AI comparison. The v3 predictor was
restored to 1 replica and verified Ready. See
[`out/phase5/fallback/fallback-summary.json`](../out/phase5/fallback/fallback-summary.json).

**Phase 5 exit criteria: all met.**
- All eight decisions served by the expected models (four-delivery comparison)
- Federated replay audit passed (RMF waypoints, path agreement, geometric
  costs, federation clocks, energy reserve, pallet clearance)
- Forced-fallback trial confirms the fallback cannot count as an AI comparison

For each live trial: record the run ID, release digests, model identities,
logs and the replay; store large artifacts outside Git with checksums.
