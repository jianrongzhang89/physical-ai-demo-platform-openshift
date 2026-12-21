# Physical AI demo platform on OpenShift

This repository brings three research demonstrations into one Helm deployment workflow.
Phase 1 provides the shared chart library, an HTTP smoke chart, a local image build,
and offline checks for the three scenario contracts. No running cluster, model weights
or research checkout are needed for these checks.

[Phase 2 build and serving guide](docs/phase-2.md) covers the four hotel
and SAM3 image recipes, their input locks, registry publication and the
private model-serving chart. See the [Phase 2 qualification record](docs/phase-2-results.md)
for local builds, OpenShift builds, registry verification and live GPU results.

| Scenario | Check available now | Live workload still to migrate |
| --- | --- | --- |
| Hotel patrol | [Two audited live floor round trips](docs/phase-3-results.md) with Open-RMF, Nav2 and SAM3, including a clean reinstall | Complete on the build site |
| Hotel red mat | [Two live Zenoh installations passed the isolation test](docs/phase-4.md); offline endpoint auditor | Guarded detour and perception-loss stop against SAM3 |
| Warehouse deck | Gazebo, RMF and Nav2 clock agreement | Zenoh federation, fine-tuning and model comparison |

See [source revisions and assets](docs/imports.md) and [historical image identities](docs/reference-images.yaml).

For the live multi-floor simulation, see the [Phase 3 hotel patrol runbook](docs/phase-3.md).

## Run the Phase 1 checks

Use Python 3.9 or later with a supported PyYAML wheel and Helm 3. CI uses Python
3.12 and Helm 3.17.3. Run from the repository root in a fresh clone.

~~~sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --only-binary=:all: --require-hashes -r requirements.txt
./tools/demo doctor
./tools/demo assets verify
./tools/demo verify --release releases/reference
./tools/demo render smoke --namespace project-a --name tour-a
./tools/demo render smoke --namespace project-b --name tour-b
python -m unittest discover -s tests -v
~~~

After dependencies are installed, these commands run offline. The tests compare
Service names and selectors across both projects, verify workload and policy wiring,
and exercise both a positive and a negative fixture per scenario. They also check
for missing and altered inputs, mutable image references, invalid site values,
dependency drift, paths outside the repository and lab-specific defaults.
The synthetic fixtures test the auditors only. They provide no live mission evidence.

## Configure a site

The CLI starts with chart defaults, then reads smoke.yaml from the release
directory and finally smoke.yaml from the site directory. Pass the project and Helm release name
explicitly on every render. The CLI resolves its built-in defaults from its own
checkout. Paths you pass are relative to the current working directory.

~~~sh
mkdir -p sites/local
cp sites/example/smoke.yaml sites/local/smoke.yaml
export DEMO_SITE=sites/local
export DEMO_RELEASE=releases/reference
./tools/demo render smoke --namespace project-a --name tour-a
~~~

A site may set viewer.enabled, service.port and resource requests and limits.
The smoke chart accepts integer cores or millicores and memory in Mi or Gi.
The viewer defaults to off. Enabling it adds an edge TLS Route and admits
OpenShift ingress traffic on the HTTP port. The page has no authentication.
By default the NetworkPolicy allows HTTP only from matching pods in the project.
The smoke render commands run locally.

The [release](releases/reference/smoke.yaml) pins the Linux AMD64 BusyBox manifest.
The chart supplies the HTTP command and a run-specific page through a ConfigMap.
The CLI checks the rendered Deployment against this release locally. Registry
pulls and cluster admission are separate checks.

## Build and run the smoke image

Install Podman with a running Linux AMD64 engine or AMD64 emulation. The initial
pull requires access to Docker Hub. The [build plan](images/build.yaml) uses the
same pinned BusyBox parent, a [locked build context](images/inputs.lock.yaml),
and a standalone page so the image can be tested without Kubernetes.

~~~sh
./tools/demo doctor --build
./tools/demo build smoke --dry-run
./tools/demo build smoke
./tests/smoke-image.sh
~~~

The test rebuilds the local image, runs it with a non-root UID, read-only root
filesystem and no external network, then compares the served page with the
checked-in file. It removes its container and leaves the local image tagged
as localhost/physical-ai-smoke:dev. Nothing is pushed. To render a published
build, put its full registry path and manifest digest in a separate release
directory as smoke.yaml and pass that directory with --release.

## Extend the platform

The [local library](charts/physical-ai-common/templates/_helpers.tpl) supplies
names, labels, ServiceAccounts, resources, Services, Routes and ingress policies.
The [smoke consumer](charts/smoke) shows the schema and selector contract.
Helm builds the pinned dependency in a temporary directory for every render.
When changing the library version, update the consumer dependency, run
`helm dependency update charts/smoke --skip-refresh` and commit Chart.lock.

The hotel-mat, warehouse-deck and warehouse-learning application charts
follow the multi-floor patrol. Keep historical image identities separate from
deployable releases. Each new target needs a source recipe, pinned inputs and
a functional test.
