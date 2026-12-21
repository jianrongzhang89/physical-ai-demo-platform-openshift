# Rebuild the hotel and serve SAM3

The [build graph](../images/build.yaml) has four Linux AMD64 targets. The
robotics base is the parent of hotel-patrol. The adapter and server build
independently. Only the server needs CUDA for inference. All four images can
be built on CPU hosts. The server build downloads several gigabytes of wheels.
Use a native AMD64 builder when possible.

| Target | Source and build checks |
| --- | --- |
| robotics-base | Pinned ROS Jazzy base, Navigation2, Open-RMF, Gazebo Harmonic, patched lift and CameraTracking libraries |
| hotel-patrol | Pinned hotel maps and generated geometry, semantic costmap with C++ tests, RGB-D capture library, all four lift and physics helpers |
| sam3-adapter | ROS, Cyclone DDS and a CPU-only HTTP backend. The image build runs unit and ROS tests and compares the installed package inventory |
| sam3-server | Python 3.12, PyTorch 2.10.0 and torchvision 0.25.0 with CUDA 12.8, SHA-256 verified SAM3 source and dependencies, separate read-only checkpoint |

## Local checks

Start with the [Python and Helm setup](../README.md). Install Podman and start
the engine. The first two commands below also run without a container engine.

~~~sh
python -m pip install --require-hashes --only-binary=:all: -r tests/requirements.lock
python -m unittest discover -s tests -v
./tools/demo doctor --build
./tools/demo build phase2 --dry-run
./tools/demo build phase2
~~~

To build one target, replace phase2 with its name. Building hotel-patrol first
builds robotics-base. The CLI assembles a clean context from the input lock,
disables layer reuse and runs the [image checks](../tests/check-image.sh) as
UID 12345. Test tags are local and mutable. A local build alone produces no
publishable release.

## Publish with one builder

Choose an empty output directory. For Podman, log in to your destination
registry and install Skopeo. The CLI reads back each manifest after pushing.
Use a project where you have permission to publish the application and its
third-party dependencies.

~~~sh
export DEMO_REGISTRY=registry.example.org/team
export DEMO_RELEASE="$PWD/out/my-build"
./tools/demo build phase2 --registry "$DEMO_REGISTRY" --output "$DEMO_RELEASE"
~~~

Alternatively, sign in with oc and choose an existing OpenShift build project.
It needs AMD64 build capacity, access to upstream registries and package sources,
and permission to create binary Docker builds, ImageStreams and test Pods.
The following command creates BuildConfigs and uses the integrated registry.
The CLI compares the build digest, ImageStreamTag and running test Pod image ID.
BuildConfigs, Builds and the versioned output tags remain available for review.

~~~sh
./tools/demo build phase2 --project "$BUILD_PROJECT" --output "$DEMO_RELEASE"
~~~

To build in OpenShift and publish to an external registry in the same command,
use both options. Sign in to the destination locally with Skopeo. The integrated
registry needs a reachable public route with a trusted certificate. Parent
images stay in the integrated registry while the build graph runs.

~~~sh
./tools/demo build phase2 --project "$BUILD_PROJECT" --registry "$DEMO_REGISTRY" --output "$DEMO_RELEASE"
~~~

The CLI copies each verified manifest through the route with digest preservation
and checks both the destination tag and digest. The local OpenShift registry
login is temporary. The destination login stays on the workstation.
The combined workflow writes a complete internal release to
`$DEMO_RELEASE/integrated` before copying. The external release is written to
`$DEMO_RELEASE` after all copies pass. For a private destination, either
configure pull access for both consuming projects or pass the internal
release directory to `tools/serve` on the build cluster. Both releases pin
the same digests.

The release directory holds images.yaml, the model-serving and hotel-patrol
values, the expected serving identity, input and asset locks, provenance and
per-image CycloneDX inventories of installed system and Python packages.
Maintain source and patch provenance with the Git revision. The inventories
do not enumerate every library compiled from source. A changed build can have
a different image digest. Never copy an earlier digest into a new release.

## Prepare the serving site

Use a fresh OpenShift AI project for serving and a distinct project for the
adapter. The projects need permission to pull the published images. For the
integrated registry grant pull access in the build project to the service
accounts used by the serving and adapter projects. This includes the default
service account used for checkpoint import. Use the site's normal policy for
these grants. The installer does not change registry access or project roles.

The serving project needs KServe Standard mode, a default storage class for an
8 GiB ReadWriteOnce claim and one BF16-capable GPU. The predictor requests
three cores and 12 GiB of RAM. The example overlay leaves placement to the
scheduler. Set nodeSelector and tolerations if required. Allow the adapter
project to reach the serving Service over TCP 8443. The chart provides no
public Route. It allows ingress from the chosen client namespace and denies
predictor egress. Check any other additive NetworkPolicies at the site.

Chart 0.2.0 requires a server built with `DATA_PORT` support. The Service
accepts mTLS on 8443 and forwards it to the model process on 8090. This
leaves the pod's 8443 and 8643 listeners available for the OpenShift AI
authorization proxy. The network policy admits the application port only.

Obtain authorized access to
[facebook/sam3](https://huggingface.co/facebook/sam3/tree/3c879f39826c281e95690f02c7821c4de09afae7)
and download sam3.pt at the revision below using the Hugging Face CLI.
Keep the checkpoint and credentials outside this checkout.

~~~sh
export SAM3_WEIGHTS="$(hf download facebook/sam3 sam3.pt --revision 3c879f39826c281e95690f02c7821c4de09afae7)"
./tools/demo weights "$SAM3_WEIGHTS"
export DEMO_SITE=sites/local
mkdir -p "$DEMO_SITE"
cp sites/example/model-serving.yaml "$DEMO_SITE/"
~~~

Set clientNamespace to the adapter project in the site file. Choose unused
checkpointClaim and tlsSecret names. Set SERVING_PROJECT to the serving
project. Check the render before provisioning.

~~~sh
./tools/demo verify model-serving
./tools/demo render model-serving --namespace "$SERVING_PROJECT" --name sam3
./tools/serve --namespace "$SERVING_PROJECT" --name sam3 --site "$DEMO_SITE" \
  --release "$DEMO_RELEASE" --weights "$SAM3_WEIGHTS"
~~~

The installer uses oc, Helm and OpenSSL with support for req -addext. It
checks admission, issues a per-installation CA and 14-day client and server
certificates, uploads the verified checkpoint, hashes it again on the PVC,
and installs the chart. The server certificate covers the release-specific
Service DNS name. The client certificate URI, server policy and allowed
project derive from the same site values. The CA key exists only in a
temporary directory. Generate fresh certificates when reprovisioning.

The [live probe](../tests/qualify_sam3.py) uses the published CPU adapter
and checks the loaded identity and both running Pod image IDs. It expects
a nonempty mask for the initial frame and an empty mask for tile-negative.
It also checks rejection of an intentionally incorrect checkpoint identity.
Only a successful probe writes qualification.json. The offline mTLS test uses
a deterministic backend and cannot establish GPU inference quality.

The installer is for a new release. It leaves the model and its credentials
installed for further tests. Use Helm uninstall with the same name and project
when finished. The externally staged PVC, server Secret, client Secret and
client ServiceAccount are outside Helm ownership. Retain or remove them under
the site's data policy. Inspect partial resources before retrying a failure.

If the checkpoint has already been staged on the configured claim, pass
`--use-existing-checkpoint` instead of `--weights`. The installer mounts the
claim read-only and verifies the entire file against the pinned release before
issuing credentials or installing the chart. This does not repair a partial
upload or adopt an existing Helm release.

## Check hotel assets before the full robotics build

After the adapter build, run `./tools/check-hotel-assets`. This creates a
temporary Linux AMD64 container, installs the map tools and rebuilds the
hotel inputs from the pinned RMF revision. It requires no historical workload
image. A passing run checks 142 assets and six lift maps. The 27 decorative
model stubs are part of the reference scenario. Their empty meshes do not
supply general-purpose furniture collision tests.

Ubuntu packages use the 20261216T180000Z archive snapshot. ROS Jazzy packages
use the 2026-11-16 snapshot. The ROS snapshot has its own signing key. The
[ROS container maintainers' signing-key discussion](https://github.com/osrf/docker_images/issues/697)
identifies the snapshot builder key. The vendored public certificate came from
[Ubuntu's public keyserver](https://keyserver.ubuntu.com/pks/lookup?op=get&search=0x4B63CF8FDE49746E98FA01DDAD19BAB3CBF125EA).
Its fingerprint is `4B63CF8FDE49746E98FA01DDAD19BAB3CBF125EA`.
The OSRF repository uses the Gazebo key checked against the SHA-256 in
the robotics recipe. The Gazebo package versions are pinned, but that
repository is a rolling archive. A removed version requires a retained
mirror or a reviewed lock update. Do not turn off APT signature checks.

## Refresh locked inputs

The recipes and the files staged in the build context are covered by
images/inputs.lock.yaml. After a reviewed edit, regenerate the entries with
`python tools/lock-inputs.py` and inspect the Git diff. Keep model weights,
site credentials, build output and validation logs out of the context.
Upgrade package snapshots separately. Check that the new package lists
resolve from the pinned parent, run the build and compare the resulting
inventory. For Python dependency updates run the following command from
the repository root with uv installed.

~~~sh
uv pip compile --python-version 3.12 --python-platform x86_64-manylinux_2_28 \
  --extra-index-url https://download.pytorch.org/whl/cu128 \
  --index-strategy unsafe-best-match --generate-hashes --no-header \
  -o components/hotel/locks/sam3.txt images/sam3-server/requirements.in
~~~

Review every dependency and its hashes before updating the context lock.
The server installs wheels or source distributions only when they match
that lock. The separate source archive and checkpoint have independent pins.
