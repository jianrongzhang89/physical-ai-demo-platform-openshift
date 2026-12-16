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
  *) exit 2 ;;
esac
# Emit one machine-readable inventory line after all gates pass.
python_bin=python3
if [ "$1" = sam3-server ]; then python_bin=/opt/sam3-venv/bin/python; fi
"$python_bin" - <<'PY'
import importlib.metadata
import json
import subprocess

packages = subprocess.check_output(["dpkg-query", "-W"], text=True)
components = [{"type": "library", "group": "deb", "name": name, "version": version}
              for name, version in (row.split("\t") for row in packages.splitlines()) if version]
components.extend({"type": "library", "group": "python", "name": dist.name, "version": dist.version}
                  for dist in importlib.metadata.distributions() if dist.name and dist.version)
print("BOM=" + json.dumps({"bomFormat": "CycloneDX", "specVersion": "1.5", "version": 1,
                           "components": components}, separators=(",", ":")))
PY
