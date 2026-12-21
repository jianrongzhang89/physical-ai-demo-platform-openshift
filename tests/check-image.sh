#!/bin/bash
# Run inside the target image with a non-root UID.
set -eo pipefail
test "$(id -u)" -ne 0
export HOME=/tmp
case "$1" in
  robotics-base|hotel-patrol)
    source /opt/ros/jazzy/setup.bash
    for file in /opt/ros/jazzy/lib/rmf_building_sim_gz_plugins/liblift.so \
                /opt/ros/jazzy/opt/gz_gui_vendor/lib/gz-gui-8/plugins/libCameraTracking.so; do
      test -s "$file"
      ldd "$file" > /tmp/libs
      if grep 'not found' /tmp/libs; then exit 1; fi
    done
    if [ "$1" = hotel-patrol ]; then
      source /opt/semantic-costmap-ws/install/setup.bash
      test -s /opt/semantic-costmap-ws/install/lib/libdemo_semantic_costmap.so
      test -s /opt/semantic-navigation/capture-lib/libgz-sensors8-rgbd_camera.so.8
      python3 scripts/validate_hotel_baseline.py hotel-assets
      # Exercise the real startup preparation without starting Xorg, ROS or Gazebo.
      grep -q '^export GZ_SIM_RESOURCE_PATH=' /entrypoint-hotel-nav2-rmf.sh
      sed '/^export GZ_SIM_RESOURCE_PATH=/,$d' /entrypoint-hotel-nav2-rmf.sh > /tmp/prepare.sh
      bash /tmp/prepare.sh
      grep -q phase8_spawn /tmp/phase8-nav-graph.yaml
      echo '9e1e43e2870e0baa5a86491a84ece05d15dc18d22be37b805225ef4b0b0b477d  /tmp/phase8-multilevel-hotel.world' | sha256sum -c -
      sha256sum --quiet -c hotel.sha256
    fi ;;
  sam3-adapter)
    source /opt/ros/jazzy/setup.bash
    python3 -c 'import rclpy, sam3_ros_node, http_backend'
    dpkg-query -W | cmp - /opt/adapter.dpkg ;;
  sam3-server)
    /opt/sam3-venv/bin/python -c 'import server, torch, torchvision, sam3.model_builder; assert torch.version.cuda=="12.8"'
    test ! -e /models/sam3.pt ;;
  zenoh-router|zenoh-bridge)
    bin=zenohd; [ "$1" != zenoh-bridge ] || bin=zenoh-bridge-ros2dds
    "$bin" --version | grep -F 'v1.5.0'
    test -s /usr/share/doc/zenoh/Cargo.lock ;;
  mat-camera)
    source /opt/ros/jazzy/setup.bash
    export SEMANTIC_RAW_INPUT=gz SEMANTIC_COMPRESSION_TRACE=1 GZ_PARTITION=mat-image-check GZ_IP=127.0.0.1
    export ROS_DOMAIN_ID=88 RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
    PYTHONPATH="/opt/ros2-demo/scripts:$PYTHONPATH" python3 /opt/mat/camera/check.py ;;
  mat-guard)
    source /opt/ros/jazzy/setup.bash
    source /opt/semantic-costmap-ws/install/local_setup.bash
    source /opt/nav2-smoother-overlay/local_setup.bash
    source /opt/nav2-controller-overlay/local_setup.bash
    export GZ_IP=127.0.0.1 GZ_PARTITION=phase5-watchdog-image-check ROS_DOMAIN_ID=85
    export LD_LIBRARY_PATH=/opt/semantic-safety/capture-lib:/usr/lib/x86_64-linux-gnu:$LD_LIBRARY_PATH
    /opt/semantic-safety/build/test_native_lease
    python3 -m unittest discover -s /opt/semantic-safety/src -p 'test_*.py'
    python3 - <<'PY'
import ctypes, glob
for pattern in ['/opt/semantic-safety/lib/*.so','/opt/semantic-safety/capture-lib/*.so.8','/opt/semantic-costmap-ws/install/lib/libdemo_semantic_costmap.so','/opt/nav2-controller-overlay/lib/libcontroller_server_core.so','/opt/nav2-smoother-overlay/lib/libvelocity_smoother_core.so']:
    libs=glob.glob(pattern); assert libs, pattern
    for lib in libs: ctypes.CDLL(lib)
from pathlib import Path
from console_server_smoke import verify
assert verify(Path('/tmp/console-check'))['passed']
PY
    ;;
  mat-viewer)
    export GZ_PARTITION=mat-image-check
    bash /opt/mat/viewer/viewer.sh & viewer=$!
    trap 'kill "$viewer" 2>/dev/null || true' EXIT
    timeout 60 bash -c 'until curl -fsS http://127.0.0.1:6080/vnc.html -o /dev/null 2>/dev/null; do sleep 1; done'
    python3 -c 'import socket; c=socket.create_connection(("127.0.0.1",5900), 5); assert c.recv(12).startswith(b"RFB ")'
    kill "$viewer"; wait "$viewer" || true; trap - EXIT ;;
  warehouse-worker)
    source /opt/ros/jazzy/setup.bash
    export PYTHONDONTWRITEBYTECODE=1
    for so in /opt/mission-src/plugins/libWarehouseTelemetry.so \
              /opt/mission-src/plugins/libMissionCart.so; do
      test -s "$so"
      ldd "$so" > /tmp/libs
      if grep 'not found' /tmp/libs; then exit 1; fi
    done
    python3 -c 'import ast, glob; [ast.parse(open(f).read(), f) for f in glob.glob("/opt/mission-src/scripts/warehouse-energy/*.py")]'
    for cfg in mission-learning-v1.json mission-serving-v1.json mission-transfer-deck-v3.json; do
      test -s "/opt/mission-src/config/warehouse-energy/$cfg"
    done
    echo '9e1e43e2870e0baa5a86491a84ece05d15dc18d22be37b805225ef4b0b0b477d  /opt/mission-src/docs/validation/warehouse-energy/phase-0/baseline-20261116/phase8-multilevel-hotel.world' | sha256sum -c - ;;
  warehouse-serving)
    python3 -c 'import torch, boto3'
    python3 -c 'import ast; [ast.parse(open(f"/opt/mission-serving/{n}").read(), n) for n in ("model.py","serve.py","serve_version.py")]'
    python3 - <<'PY'
import sys
sys.path.insert(0, "/opt/mission-serving")
import model
m = model.MissionModel()
assert m is not None
PY
    test ! -e /mnt/mission/v1.pt ;;
  warehouse-training)
    python3 -c 'import torch, boto3'
    python3 -c 'import ast; [ast.parse(open(f"/opt/mission/{n}").read(), n) for n in ("train.py","deck_model.py","deck_task.py","deck_pipeline.py","pipeline_task.py","adapt_model.py","model.py")]'
    python3 -c 'import sys; sys.path.insert(0, "/opt/mission"); import model; model.MissionModel()' ;;
  *) exit 2 ;;
esac
# Emit one machine-readable inventory line after all gates pass.
python_bin=python3
if [ "$1" = sam3-server ]; then python_bin=/opt/sam3-venv/bin/python; fi
"$python_bin" - <<'PY'
import importlib.metadata
import json
import shutil
import subprocess

components = []
if shutil.which("dpkg-query"):
    packages = subprocess.check_output(["dpkg-query", "-W"], text=True)
    components.extend({"type": "library", "group": "deb", "name": name, "version": version}
                      for name, version in (row.split("\t") for row in packages.splitlines()) if version)
elif shutil.which("rpm"):
    packages = subprocess.check_output(["rpm", "-qa", "--queryformat", "%{NAME}\t%{VERSION}\n"], text=True)
    components.extend({"type": "library", "group": "rpm", "name": name, "version": version}
                      for name, version in (row.split("\t") for row in packages.splitlines()) if version)
components.extend({"type": "library", "group": "python", "name": dist.name, "version": dist.version}
                  for dist in importlib.metadata.distributions() if dist.name and dist.version)
print("BOM=" + json.dumps({"bomFormat": "CycloneDX", "specVersion": "1.5", "version": 1,
                           "components": components}, separators=(",", ":")))
PY
