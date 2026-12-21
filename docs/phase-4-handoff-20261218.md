# Phase 4 handoff — guarded red-mat migration (updated 18 December 2026, evening)

**Supersedes the morning handoff.** Work in `physical-ai-demo-platform-openshift`
(the sibling checkout), not the research repository. The detailed runbook and
evidence index is [`docs/phase-4.md`](phase-4.md); Phase 4 exit criteria are in
[`docs/physical-ai-migration-plan.md`](physical-ai-migration-plan.md#phase-4--add-guarded-red-mat-avoidance-and-zenoh).

## Current status

The **moving detour gate is PASSED** (18 December) and the **detour
regression against the updated chart + fixed guard image is PASSED**
(21 December; identical physical outcome — endpoint 0.0869 m, hull clearance
+0.0467 m). Evidence:
[`detour/`](evidence/phase-4-20261218/detour/) and
[`detour-regression/`](evidence/phase-4-20261218/detour-regression/).

The **camera-path-loss gate is PASSED** (20 December, attempt 9): guarded
stop at 472 ms with `semantic_stale`, applied zero at 1.58 ms, confirmed
stationary in 770 ms, and the late-success no-restart proof passed over 494
native samples. Evidence:
[`camera-loss-pass/`](evidence/phase-4-20261218/camera-loss-pass/).

Harness fixes landed during 18–21 December (no acceptance threshold changed):
the guard `request()` arming-audit race (image `4953cf77…`), hotel-mat
placement hooks + raised zenoh CPU budgets, the preflight warm-up patience
(25 → 120 s), stage-mat's exec timeout (50 → 170 s), and the verifier
subprocess budget (`PHASE5_FIXTURE_TIMEOUT_S` 1200 → 1500 s). See
[`docs/phase-4.md`](phase-4.md) for the full attempt histories and the
route-latency marginality analysis.

**Remaining exit work:** the Phase 3 patrol regression was **deferred by
decision on 21 December** to proceed to Phase 5: every 16-core worker on the
cluster was request-saturated across 18–20 December (145%+ of allocatable
requests), and no worker could accept the patrol pod; the A10G nodes cap the
simulator at RTF 0.57–0.73, below the ~1.0 the qualified run enjoyed,
starving the adapter's 500 ms sim-time capture contract. No code or
configuration defect — the identical digests and chart passed twice on
17 December. Re-run it on a quieter cluster or a reserved worker; the
qualified L40S predictor `mat-l40s-2038` is left deployed and halves the
backend latency, easing the patrol's capture-age budget. The Phase 4 exit
criteria are not fully met until this regression is evidenced; the skip is
recorded, not resolved.

## Fixes landed during the 18 December session (all chart/harness level; no acceptance threshold changed)

1. `components/mat/guard/hotel_guard_adapter.py` — `request()` no longer runs
   the synchronous graph audit when the background audit thread is fresh; the
   audit stall had expired the armed-semantic leases before arming. **mat-guard
   rebuilt**: digest `sha256:4953cf77…`, build in `out/phase4/guard3/`,
   values in `out/phase4/guarded-values-fixed.yaml` (only `guardImage` differs
   from the previous `out/phase4/guarded-values.yaml`). The file was staged
   (`git add components/mat images/mat-guard`) and `images/inputs.lock.yaml`
   refreshed.
2. `charts/hotel-mat` + `charts/physical-ai-common` — optional
   `perceptionNodeSelector`/`perceptionTolerations`/`routerNodeSelector`/`routerTolerations`
   values (schema updated), and zenoh router/bridge CPU budgets raised to
   requests 500m / limits 2. `tools/stage-mat` accepts the new site keys.
   Site file: `out/phase4/l40s-detour-20261218T203817Z/fixture-site-colocated.yaml`
   (perception+router on `ip-10-0-55-116`, fixture render on `ip-10-0-30-1`).
   Re-check node load before reusing; the A10G nodes are shared.

## Cluster state as of 18 December evening

- Original shared `sam3` predictor in `physical-ai-sam3`: 3/3 Running on
  `ip-10-0-60-135`, pod UID `54f3c90e-8838-41c7-b94f-497b8fd20c7c`,
  `sam3-checkpoint` PVC Bound — unchanged all day.
- The qualified trial predictor `mat-l40s-2038` (L40S, `ip-10-0-45-180`,
  checkpoint copy `mat-l40s-2038-checkpoint`, pull role `mat-l40s-2038-pull`,
  TLS/SA `mat-l40s-2038-*`) is **left deployed** to make the next camera-loss
  attempt cheap. Remove all of these when Phase 4 closes.
- `zhang-test` has no `mat-demo` release; port 6080 free.
- All 18 December evidence is under `out/phase4/l40s-detour-20261218T203817Z/`
  (detour, detour-2, camera-loss-2..7) with per-attempt `failure-summary.json`
  files; the important pieces are mirrored in `docs/evidence/phase-4-20261218/`.

## Next action: retry the camera-loss trial with the operator present

The procedure is the morning handoff's, with these updates:

```sh
cd ../physical-ai-demo-platform-openshift
export PATH="$PWD/.venv/bin:$PATH"
run=out/phase4/camera-loss-$(date -u +%Y%m%dT%H%M%SZ); mkdir -p "$run"
tools/stage-mat --namespace zhang-test --name mat-demo \
  --values out/phase4/guarded-values-fixed.yaml \
  --site out/phase4/l40s-detour-20261218T203817Z/fixture-site-colocated.yaml \
  --output "$run" --trial camera-loss
```

- **The operator must be at the viewer before staging completes** — the
  verifier's 1,200 s window and the 600 s operator hold start at bring-up.
  Two installations were lost on 18 December to absent operators.
- ~1-in-6 stagings hits the transient-local `label_info` latch race at
  bring-up (`WaitTimeout: label metadata relayed…`); restage immediately — it
  does not consume the operator window.
- If the run stops `native_lease_margin_exhausted` during motion start, that
  is the RTF-0.5 command-budget marginality: preserve the evidence, restage,
  and roll again (the passing detour proves the chain is winnable). If it
  recurs twice in a row, stop and escalate the fixture RTF budget to the
  maintainers rather than continuing to retry.
- **Attempt 8 (19 Dec) reached clean motion start for the first time** and
  then hit an ~89 s whole-pod stall (all pod containers froze; the gate
  correctly tripped semantic_stale on resume). Watch the pod/node live during
  the armed window (`oc adm top pod`, node dmesg via a debug pod); if the
  stall recurs, capture node telemetry at the freeze and try a different
  render node in the site file before any further diagnosis.
- After a pass: verify the guarded stop (mode-qualified reason within 10 s of
  injection, zero velocity within 100 ms of the 500 ms trigger) and the
  no-restart proof through the 30 s late-success window; collect evidence
  before teardown; then **re-run the detour** (chart + guard image changed)
  and the **Phase 3 patrol regression**, then clean up all trial resources
  and verify the original shared predictor is untouched.

## Patrol regression — attempted 18 December evening, blocked by cluster capacity

Four attempts ([summary](../../../../out/phase4/patrol-regression-20261218/failure-summary.json))
never reached a ready adapter: at RTF 0.57–0.73 on the currently loaded
cluster, the patrol's capture freshness contract (500 ms in sim time) erodes
from both ends (captures ~0.3 s sim-late at 2.9–4/s; the sim clock advances
slower than wall), producing a retry storm that saturates the 200m
kube-rbac-proxy (RemoteDisconnected/SSLEOF) and trips KServe 429s. The
original node is now at 145% CPU-request overcommit. **No code or
configuration defect** — the same digests and chart passed twice on
17 December on a then-quiet node. Re-run when the cluster is quieter or on a
reserved worker; using the qualified L40S predictor halves backend latency
and helps the budget.

Do not relax the frozen perception or physical acceptance thresholds. Do not
claim the Phase 4 exit criteria are met until the moving detour (done),
camera-loss stop/no-restart, and patrol regression are all evidenced.
