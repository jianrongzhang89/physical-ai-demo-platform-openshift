# Developer guide — physical AI demo platform

This guide rebuilds and runs the platform from a clean checkout with no
access to the original migration environment. It covers both builders,
all three demos, the learning workflow, evidence collection and teardown.

Prerequisites: OpenShift access (`oc`, cluster role to create projects),
Helm 3, the repository Python environment (`.venv`), podman 5.x for the
local builder path, and (for demos) a site that provides SAM3 model
serving. All commands run from the repository root.

## 1. Build

All build inputs are locked: `images/inputs.lock.yaml` (contexts and
recipes), `images/bases.lock.yaml` (pinned base images), and
`assets/manifest.yaml` (pinned assets). The build fails if any input
differs from its lock. Verify locks before building:

```sh
export PATH="$PWD/.venv/bin:$PATH"
tools/lock-inputs.py --check   # verify locked inputs match
```

Build groups and targets (in this order — children need their parents):

| Invocation | Builds |
|---|---|
| `tools/demo build phase2 --project "$PROJECT" --output "$REL/phase2"` | robotics-base, hotel-patrol, sam3-adapter, sam3-server |
| `tools/demo build transport --project "$PROJECT" --output "$REL/transport"` | zenoh-router, zenoh-bridge |
| `tools/demo build mat-camera --project "$PROJECT" --parent-release "$REL/phase2" --output "$REL/mat-camera"` | mat-camera (repeat for mat-viewer, mat-guard) |
| `tools/demo build warehouse-worker --project "$PROJECT" --output "$REL/warehouse-worker"` | robotics-base + hotel-patrol + warehouse-worker |
| `tools/demo build warehouse-serving --project "$PROJECT" --output "$REL/warehouse-serving"` | warehouse-serving |
| `tools/demo build warehouse-training --project "$PROJECT" --output "$REL/warehouse-training"` | warehouse-training |

`--project` selects the OpenShift binary builder (images land in the
integrated registry, each image check runs in a cluster pod). Omit
`--project` to build with podman locally (checks run in local
containers); optionally add `--registry host/project` to push.

Every build writes a release directory: `images.yaml` (pinned digests),
`provenance.json` (builder, inputs and assets digests, test status),
`bases.lock.yaml`, `build.yaml`, `inputs.lock.yaml`, `assets.yaml` and
one `*.cdx.json` SBOM per target. A build target only passes if its
check (`tests/check-image.sh`) succeeds **and** the running image
matches the published digest.

Notes:
- The KFP SDK is not needed inside any image; pipeline compilation
  happens on the development machine (`pip install kfp==2.16.1
  kfp-kubernetes boto3`).
- The training-time transfer-deck code is frozen at
  `components/warehouse/training-time/` (digest `2483105f…`). Do not
  replace it with the research working copy: `model.py` changed after
  the original training and serving verifies its digest.

## 2. Demo — multi-floor RMF patrol (hotel)

Install the qualified SAM3 service first (phase 2 release) and note the
serving namespace, private Service name and client TLS Secret. Copy
`sites/example/hotel-patrol.yaml` to a site file and set those values.

```sh
./tools/demo verify hotel-patrol
patrol() { ./tools/demo "$1" hotel-patrol --namespace "$CLIENT_PROJECT" --name tour "${@:2}"; }
patrol up
patrol preflight --output out/run1/preflight
patrol run --output out/run1/mission
patrol collect --output out/run1/recovered   # optional recovery
patrol down
```

One dispatch per Pod. A nonzero exit or missing `audit.json` is not a
pass. The chart requests five CPU cores and 9 GiB combined; configure
placement in the site overlay to match cluster capacity. Review the
scene via `oc -n "$CLIENT_PROJECT" port-forward svc/tour-hotel-patrol
6080:6080` (view-only VNC; no public Route).

## 3. Demo — single-floor served detour (mat)

Needs the phase2 release (parent), the transport images, and a site
file with serving namespace/service/client Secret and render node
selection.

```sh
run=out/mat-$(date +%s); mkdir -p "$run"
tools/demo build transport --project "$PROJECT" --output "$run/build"
tools/mat-values --phase3 "$PHASE3" --router "$run/build" --bridge "$run/build" \
  --camera "$REL/mat-camera" --viewer "$REL/mat-viewer" --guard "$REL/mat-guard" > "$run/mat.yaml"
tools/stage-mat --namespace "$PROJECT" --name mat-demo --values "$run/mat.yaml" \
  --site "$SITE" --output "$run/staged"
oc -n "$PROJECT" port-forward --address 127.0.0.1 pod/mat-demo-hotel-mat-fixture 6080:6080
```

The fixture holds for its suite deadline (1,200 s). Teardown is
`helm uninstall mat-demo -n "$PROJECT" --wait`. The camera-loss trial
uses `--trial camera-loss` on a **new** installation. Full runbook:
[phase-4](phase-4.md).

## 4. Demo — federated transfer-deck comparison (warehouse)

Prerequisites: the mission predictors (v1 and candidate) serving in a
site namespace, a checkpoint PVC with the hash-verified v1/v3 pair, the
zenoh router/bridge and warehouse-worker images, and pull-role grants
for **every** delivery ServiceAccount — the deck chart's rmf/nav2 pods
run under the namespace `default` SA (no token mounted), the router and
gazebo pods under the mission client SA. Bind `system:image-puller`-
equivalent roles in the image project for both. The delivery chart
mounts its ConfigMap at `/mission` and the zenoh bridges must use
`tcp/` (not `tcp://`) in connect endpoints — these conventions are
load-bearing.

```sh
# values: routerImage, workerImage, bridgeImage, identities (JSON),
# serving.service, version (v1|v3), payload (0.0|0.5), rtf
tools/compare-deliveries            # four-delivery comparison + collection
tools/verify-deliveries-phase6.py   # verdict (identities, sides, timings)
```

## 5. Learning workflow (fine-tune reproduction)

The site Data Science Pipelines application provides the pipeline
runtime; the frozen manifests and dataset bundles live in the site
object store (bucket `warehouse-missions`, prefix
`mission-learning/transfer-deck`). The pipeline pods need pull access
to the training image and the `mission-artifact-store` Secret
(`accesskey`/`secretkey`).

```sh
# dev machine needs: pip install kfp==2.16.1 kfp-kubernetes boto3
tools/deck_run.py compile adapt                       # pipeline.yaml from frozen code
tools/deck_run.py submit adapt --manifest <digest>    # frozen adapt manifest
tools/deck_run.py retrieve adapt --endpoint http://127.0.0.1:19000 --wait \
  # (port-forward: oc -n warehouse-energy port-forward svc/minio-mission 19000:9000)
tools/deck_run.py submit test --manifest <digest>     # frozen evaluation manifest
tools/deck_run.py retrieve test --endpoint http://127.0.0.1:19000 --wait
tools/deck_run.py register adapt                      # registry readback
```

Exit gates (from `scorecard.json`): mean gain ≥ 5 s, 95% CI entirely
above zero, legacy regression ≤ 2 s. Validate served predictions against
the candidate checkpoint with `tools/validate_served.py` (Job spec in
[phase-6](phase-6.md); the validation pod needs the
`mission-client: warehouse-mission-v1` label to pass the predictor
NetworkPolicy).

## 6. Evidence, recovery and teardown

- Every demo tool collects evidence before teardown (Pod UID, image
  IDs, rendered configuration, model identity, audit results). Large
  artifacts stay outside Git; store checksums instead.
- If a terminal disconnects mid-run: check `status`/`oc get pods`, then
  `collect` before uninstalling.
- Uninstall order: delivery/trial releases (`helm uninstall … --wait`),
  then the fixture. Keep shared services (model serving, DSP, object
  store, model registry) installed — they are site infrastructure, not
  per-demo.
- Known failure modes and their fixes are recorded in the phase
  runbooks ([phase-3](phase-3.md), [phase-4](phase-4.md),
  [phase-5](phase-5.md), [phase-6](phase-6.md)).
