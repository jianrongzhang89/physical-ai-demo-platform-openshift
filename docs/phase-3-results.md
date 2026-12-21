# Phase 3 hotel patrol qualification

**Passed on the build site, 17 December 2026.** Two installations of the
same chart, image digests and site values completed L1 → L3 → L1 via Lift2.
All 11 Nav2 goals succeeded in each run, both robots finished idle at spawn,
and both saved results passed the independent auditor.

| Run | Task | Minimum physical mat clearance | Minimum moving-plan clearance | Final distance from spawn | Semantic plans after L1 return |
| --- | --- | ---: | ---: | ---: | ---: |
| [First audit](evidence/phase-3-20261217/run-1/audit.json) | `patrol.dispatch-d2d6977f4c` | 0.664 m | 0.661 m | 0.0184 m | 37 |
| [Fresh install audit](evidence/phase-3-20261217/run-2/audit.json) | `patrol.dispatch-a457234290` | 0.664 m | 0.661 m | 0.0197 m | 34 |

Each stationary preflight found nine lethal mat samples and 0.5203 m of
planned clearance. `collect` recovered a byte-identical mission result on
each installation. Both hotel releases were removed; the separately
installed SAM3 service remained Ready across teardown and reinstall.
All four [release image digests](evidence/phase-3-20261217/images.yaml) were
read back from Quay. The live runs used the same digests in the integrated
registry. The 24 offline platform tests also passed.

The [evidence directory](evidence/phase-3-20261217/) contains both complete
compressed mission records, their SHA-256s, Pod identities, preflights and
audits. To repeat an audit without a cluster, from the repository root:

```sh
e=docs/evidence/phase-3-20261217/run-1  # or run-2
f=$(mktemp)
gzip -dc "$e/patrol.json.gz" > "$f"
python3 scenarios/hotel-patrol/audit.py "$f"
rm "$f"
```

## 17 December 2026: first installation

The `tour` Helm release ran the Phase 2 simulator and CPU adapter in the
client project against the qualified, private SAM3 predictor. The default
five-core request could not be scheduled on a worker. A site-only overlay
used a lightly loaded, untainted worker with a two-core combined request;
the simulator's ceiling remained eight cores. No workloads were moved.

Gazebo displayed the robot and red mat; Open-RMF registered the robot at
the L1 spawn, and Nav2 exposed its map service and navigation action. The
adapter emitted detections, but its readiness was unstable. ROS discovery
showed **two** `/robot_1/camera/capture_trace` publishers: the Gazebo bridge
and the camera compressor. Alternating sensor and ROS-receipt timestamps
repeatedly reset the source epoch. No patrol was dispatched. The failed
Pod was uninstalled; the separate model service remained Ready.

The corrected hotel source removes the compressor's receipt-based capture
publisher and keeps its compression diagnostics. The CLI checks the sole
sensor bridge publisher and pinned serving identity before each preflight
and dispatch. Freshness limits, physical safety checks and independent
audit thresholds are unchanged. Evidence from this attempt is in the build
host's `out/phase3/first` directory.

## Timing and fleet reporting

The sensor-only image eliminated the duplicate epochs. With software
rendering, the eight-core limit left little of the 500 ms capture budget for
inference. A site overlay set four Mesa worker threads per rendering process
and a twelve-core simulator limit on the same lightly loaded worker. The
stationary preflight then passed using the original A10G SAM3 service.

The first moving attempt (`patrol.dispatch-6d11cbbec7`) cancelled on L1.
RMF's reported pose lagged the physical pose by up to 0.827 m; the monitor's
0.75 m divergence limit stopped the task. Its evidence is retained under
`out/phase3/tuned/mission-live`. The fleet adapter was already updating the
robot state at 4 Hz but the fleet topic was publishing it at 1 Hz. The chart
sets `publish_fleet_state: 4.0` so those updates reach the monitor. The same
divergence check measured maxima of 0.365 m and 0.369 m in the accepted runs.
