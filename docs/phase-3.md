# Run the multi-floor hotel patrol

Both the first patrol and the clean reinstall passed the [Phase 3 acceptance audit](phase-3-results.md).

Install the [qualified SAM3 service](phase-2-results.md) first. Use the client
project holding its client TLS Secret. The release directory must include the
four pinned image references, `hotel-patrol.yaml`, and `serving-identity.json`.
Use a hotel image with the sensor-only capture trace fix. The shared model
server and its checkpoint stay installed across hotel runs.

The `hotel-patrol` chart runs one Gazebo / Open-RMF / Nav2 simulator and one
CPU inference adapter in the same Pod. ROS discovery stays on loopback. The
adapter alone mounts the client credentials. The hotel starts idle, with the
mat across the direct path from the L1 spawn to Lift2. By default the two
containers request a combined five CPU cores and 9 GiB. Configure placement
and simulator resources in the site overlay to match available capacity.

## Run and collect evidence

Set `DEMO_SITE` to the site directory. Copy `sites/example/hotel-patrol.yaml`
there and set the serving namespace, private Service name and client Secret.
Set `DEMO_RELEASE` to the published build directory and `CLIENT_PROJECT` to
the adapter project. From the repository root:

```sh
./tools/demo verify hotel-patrol
patrol() { ./tools/demo "$1" hotel-patrol --namespace "$CLIENT_PROJECT" --name tour "${@:2}"; }
patrol up
patrol status
oc -n "$CLIENT_PROJECT" rollout status deployment/tour-hotel-patrol --timeout=10m
```

Review the scene through a local port forward: `oc -n "$CLIENT_PROJECT"
port-forward svc/tour-hotel-patrol 6080:6080`. Open
`http://localhost:6080/vnc_lite.html?autoconnect=true&scale=true`. The chart
does not publish the interactive desktop as an unauthenticated public Route.

```sh
patrol preflight --output out/run1/preflight
patrol run --output out/run1/mission
# Optionally recover the saved mission into a separate directory before teardown:
patrol collect --output out/run1/recovered
patrol down
```

`preflight` checks current serving identity, the source of camera timestamps,
lethal costs on the mat, and planned clearance without moving the simulator.
Only `run` dispatches an RMF task, and the trial repeats its preflight before
dispatch. One dispatch is permitted per Pod. If the terminal disconnects,
inspect `status` and `collect` the result before uninstalling. A nonzero exit
or missing `audit.json` is not a pass.

Each evidence directory includes Pod UID and image IDs, rendered configuration,
the release image list, model identity, and the saved trial result. `run` and
`collect` invoke the independent `scenarios/hotel-patrol/audit.py`. The audit
requires both floor transitions, successful Nav2 actions, supported lift
travel, restored L1 mat costs, at least 0.20 m physical and moving-plan mat
clearance, and an idle finish less than 0.40 m from spawn. Repeat `up`,
`preflight`, `run`, and `down` with a new evidence directory for the reinstall
acceptance test.

## Source and capture timing

The chart ports `helm/phase8-multilevel-demo` at research revision `a11ffa23`.
The adapter label-policy shim is imported from that chart. The hotel image
already holds the entrypoint, Nav2 configuration, simulator assets and trial;
the chart does not overwrite those files. It mounts a fleet configuration
that publishes the RMF fleet state at the same 4 Hz as the adapter's pose updates.
The patched Gazebo sensor publishes
the exposure trace through the RGB-D bridge. The compressor publishes its
separate compression trace only. The CLI rejects a missing or second
capture-time authority before a preflight or dispatch.
