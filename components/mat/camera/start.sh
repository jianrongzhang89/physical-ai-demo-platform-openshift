#!/bin/bash
set -eo pipefail
: "${GZ_PARTITION:?set the private fixture partition}" "${ROS_DOMAIN_ID:?set the fixture camera domain}" "${CYCLONEDDS_URI:?set the pod-local DDS configuration}"
export GZ_IP=127.0.0.1 SEMANTIC_RAW_INPUT=gz SEMANTIC_COMPRESSION_TRACE=1
export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp HOME=/tmp
source /opt/ros/jazzy/setup.bash
exec python3 /opt/ros2-demo/scripts/camera_compressor.py
