#!/bin/sh
# Run the built image's default command under an arbitrary OpenShift-style UID.
set -eu
cd "$(dirname "$0")/.."
./tools/demo doctor --build
./tools/demo build smoke
container=$(podman run -d --platform linux/amd64 --network none --read-only \
  --cap-drop ALL --user 12345:0 localhost/physical-ai-smoke:dev)
trap 'podman rm --force "$container" >/dev/null' EXIT
for attempt in 1 2 3 4 5; do
  if podman exec "$container" wget -qO- http://127.0.0.1:8080/ | cmp - images/smoke/index.html; then
    echo "Smoke image served the expected page"
    exit 0
  fi
  sleep 1
done
podman logs "$container"
exit 1
