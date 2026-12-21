#!/bin/bash
set -eo pipefail
export HOME=/tmp/viewer-home DISPLAY=:99 QT_QPA_PLATFORM=xcb QT_X11_NO_MITSHM=1
export LIBGL_ALWAYS_SOFTWARE=1 LP_NUM_THREADS=2 NVIDIA_VISIBLE_DEVICES=void
: "${GZ_PARTITION:?set the private fixture partition}"
export GZ_IP=127.0.0.1
export GZ_SIM_RESOURCE_PATH=/opt/ros2-demo/hotel-assets/models:/opt/ros2-demo/hotel-assets:/opt/rmf_demos_ws/install/share/rmf_demos_assets/models
mkdir -p "$HOME" /tmp/viewer-runtime
mkdir -p /tmp/viewer-fps
export GALLIUM_HUD=fps GALLIUM_HUD_VISIBLE=false GALLIUM_HUD_PERIOD=1
export GALLIUM_HUD_DUMP_DIR=/tmp/viewer-fps
chmod 700 /tmp/viewer-runtime
export XDG_RUNTIME_DIR=/tmp/viewer-runtime
source /opt/ros/jazzy/setup.bash
source /opt/rmf_demos_ws/install/setup.bash
trap 'kill $(jobs -pr) 2>/dev/null || true' EXIT
Xorg :99 -config /etc/X11/xorg-dummy.conf -nolisten tcp -logfile /tmp/viewer-xorg.log &
sleep 2
openbox >/tmp/viewer-openbox.log 2>&1 &
x11vnc -display :99 -rfbport 5900 -listen 127.0.0.1 -viewonly -shared -forever -nopw -noxdamage -noscr -clip 964x628+0+0 -wait 20 -defer 10 >/tmp/viewer-vnc.log 2>&1 &
websockify --web /usr/share/novnc 127.0.0.1:6080 127.0.0.1:5900 >/tmp/viewer-web.log 2>&1 &
gz sim --force-version 8 -g -v 3 --gui-config /opt/mat/viewer/gui.config >/tmp/viewer-gui.log 2>&1 &
# Attach only after the GUI's own services are ready. These services affect
# the camera, never the robot or world state.
initialize_camera_follow() {
  for _attempt in $(seq 1 90); do
    if gz service -s /gui/follow --reqtype gz.msgs.StringMsg --reptype gz.msgs.Boolean \
        --timeout 2000 --req 'data: "robot_1"' 2>/dev/null | grep -q 'data: true' &&
       gz service -s /gui/follow/offset --reqtype gz.msgs.Vector3d --reptype gz.msgs.Boolean \
        --timeout 2000 --req 'x: 0 y: 0 z: 5' 2>/dev/null | grep -q 'data: true'; then
      echo 'Camera following robot_1 overhead'
      return 0
    fi
    sleep 1
  done
  echo 'Camera follow initialization timed out' >&2
  return 1
}
initialize_camera_follow >/tmp/viewer-camera.log 2>&1 &
wait
