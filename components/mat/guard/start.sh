#!/bin/bash
set -eo pipefail
: "${PHASE5_OPERATOR_DEMO_TOKEN:?fresh operator gate required}" "${GZ_PARTITION:?set the private fixture partition}"
[[ "$GZ_PARTITION" == phase5-watchdog-* && "$ROS_DOMAIN_ID" == 85 && "$GZ_IP" == 127.0.0.1 ]]
[[ "$PHASE5_SUITE" == hotel-guarded && "$PHASE6_SEMANTIC_ARM" == on && "$PHASE5_SERVED_TOPOLOGY" == 1 ]]
export HOME=/tmp PYTHONDONTWRITEBYTECODE=1
source /opt/ros/jazzy/setup.bash
source /opt/semantic-costmap-ws/install/local_setup.bash
source /opt/nav2-smoother-overlay/local_setup.bash
source /opt/nav2-controller-overlay/local_setup.bash
exec python3 /opt/semantic-safety/src/run_native_suite.py
