#!/bin/sh
set -eu
install -m 0644 "$(dirname "$0")/ros-snapshot.asc" /usr/share/keyrings/ros-snapshot.asc
cd /etc/apt/sources.list.d
sed -i -E 's#^URIs: http://(archive|security).ubuntu.com/ubuntu/?$#URIs: https://snapshot.ubuntu.com/ubuntu/20261216T180000Z/#' ubuntu.sources
grep -q '^URIs: https://snapshot.ubuntu.com/' ubuntu.sources
ros=$(grep -l '^URIs: http://packages.ros.org/ros2/ubuntu' ./*.sources)
cat >/tmp/ros-snapshot.sources <<'SOURCES'
Types: deb
URIs: http://snapshots.ros.org/jazzy/2026-11-16/ubuntu
Suites: noble
Components: main
Signed-By: /usr/share/keyrings/ros-snapshot.asc
SOURCES
mv /tmp/ros-snapshot.sources "$ros"
printf 'Acquire::Retries "4";\n' > /etc/apt/apt.conf.d/90physical-ai
