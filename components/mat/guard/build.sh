#!/bin/bash
# Build against the qualified Phase 3 package baseline. No apt upgrades.
set -eo pipefail
root=/opt/semantic-safety
source /opt/ros/jazzy/setup.bash
cd /tmp
fetch() {
  local repo=$1 rev=$2 digest=$3 dir=$4
  curl -fsSL --retry 3 "https://codeload.github.com/$repo/tar.gz/$rev" -o source.tgz
  echo "$digest  source.tgz" | sha256sum -c -
  mkdir "$dir"; tar -xzf source.tgz --strip-components=1 -C "$dir"; rm source.tgz
}
fetch gazebosim/gz-sim 1f03fd8b5c61b68361dd5a8ea42532873eae810a 78a0deba8645b89b5b9cb99b3f10694329fd2b528e0293f3058cf52c3c8a46fd gz-sim
fetch gazebosim/gz-sensors 75f34ea7553df3589e026147c7496431951ea95c a9727856ca3e6cead2a41f8bbee6409a8890efcd982ec31251806565a3a751c8 gz-sensors
fetch ros-navigation/navigation2 58e4019eb149ed4387938d9cd13f38659b86f754 012e48b0ed89e777c36fd303fe8bb464a08ee4508c8f7198579a2348b15cc354 nav2
patch --fuzz=0 -d gz-sim -p1 < "$root/src/gz-sim-sensors-postupdate.patch"
patch --fuzz=0 -d gz-sensors -p1 < "$root/src/gz-capture-trace.patch"
patch --fuzz=0 -d nav2 -p1 < "$root/src/nav2_velocity_smoother-frame-preserve.patch"
patch --fuzz=0 -d nav2 -p1 < "$root/src/nav2_controller-goal-capture.patch"
mkdir -p "$root/lib" "$root/capture-lib"
# Select the OSRF SDK matching the system simulator before ROS vendor metadata.
export PKG_CONFIG_PATH=/usr/lib/x86_64-linux-gnu/pkgconfig:${PKG_CONFIG_PATH:-}
test "$(pkg-config --modversion gz-sim8)" = 8.16.0
test "$(pkg-config --modversion gz-sensors8)" = 8.4.0
g++ -std=c++17 -O2 -fPIC -shared -Igz-sim/src/systems/sensors gz-sim/src/systems/sensors/Sensors.cc \
    $(pkg-config --cflags gz-sim8-rendering gz-sim8 gz-sensors8 gz-common5 gz-common5-profiler gz-plugin2-loader gz-plugin2-register gz-math7 sdformat14) \
    -lgz-sim8-rendering -lgz-sim8 -lgz-common5-events -lgz-common5 -lgz-common5-profiler \
    -lgz-sensors8-camera -lgz-sensors8-depth_camera -lgz-sensors8-gpu_lidar -lgz-sensors8-rgbd_camera \
    -lgz-sensors8-thermal_camera -lgz-sensors8-boundingbox_camera -lgz-sensors8-segmentation_camera \
    -lgz-sensors8-wide_angle_camera -lgz-sensors8-rendering -lgz-sensors8 -lgz-rendering8 \
    -lgz-plugin2-loader -lgz-plugin2 -lgz-transport13 -lgz-msgs10 -lprotobuf -lsdformat14 -lgz-math7 -lgz-utils2 -luuid \
    -Wl,-z,defs -Wl,-soname,libgz-sim-sensors-system.so -o "$root/lib/libgz-sim-sensors-system.so"
cp "$root/src/SemanticCaptureTrace.hh" gz-sensors/src/
g++ -std=c++17 -O2 -fPIC -shared -DRgbdCameraSensor_EXPORTS -Igz-sensors -Igz-sensors/src gz-sensors/src/RgbdCameraSensor.cc \
    $(pkg-config --cflags --libs gz-sensors8-camera gz-sensors8-rendering gz-common5-profiler) \
    -lgz-sensors8-camera -lgz-sensors8-rendering -Wl,-z,defs -Wl,-soname,libgz-sensors8-rgbd_camera.so.8 \
    -o "$root/capture-lib/libgz-sensors8-rgbd_camera.so.8"
cmake -S "$root/src" -B "$root/build" -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$root" -DCMAKE_PREFIX_PATH=/usr
cmake --build "$root/build" -j2; ctest --test-dir "$root/build" --output-on-failure; cmake --install "$root/build"
cmake -S "$root/console-launcher" -B console -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$root" -DCMAKE_PREFIX_PATH=/usr
cmake --build console -j2; cmake --install console
export CMAKE_BUILD_PARALLEL_LEVEL=2 MAKEFLAGS=-j2
for pair in nav2_velocity_smoother:smoother nav2_controller:controller; do
  pkg=${pair%:*}; overlay=${pair#*:}
  colcon build --base-paths "nav2/$pkg" --packages-select "$pkg" --merge-install --build-base "/tmp/build-$overlay" \
    --install-base "/opt/nav2-$overlay-overlay" --cmake-args -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF
done
rm -rf /tmp/{gz-sim,gz-sensors,nav2,console,build-smoother,build-controller,log}
