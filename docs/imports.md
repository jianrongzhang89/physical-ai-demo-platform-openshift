# Research imports

The source is [jianrongzhang89/robots-demo-platform-openshift at a11ffa23](https://github.com/jianrongzhang89/robots-demo-platform-openshift/tree/a11ffa233b461e26c83b7bb87d11bc830320f725).
The full reference revision is `a11ffa233b461e26c83b7bb87d11bc830320f725`.
It predates the warehouse GPU training changes. The original repository remains
the comparison baseline. The new repository has no runtime dependency on it.

| New path | Path in the source revision | Import |
| --- | --- | --- |
| scenarios/hotel-patrol/audit.py | demo/phase8_multilevel_audit.py | Unchanged |
| scenarios/hotel-mat/audit.py | scripts/semantic-navigation/g5_demo_result.py | Unchanged |
| scenarios/warehouse-deck/audit.py | scripts/warehouse-energy/mission_audit.py and scripts/warehouse-energy/build_deck_replay.py | Extracted require and check_federation to isolate the clock check from replay generation |
| assets/worlds/phase8-multilevel-hotel.world | docs/validation/warehouse-energy/phase-0/baseline-20261116/phase8-multilevel-hotel.world | Unchanged, 137924 bytes |
| components/transport/hotel-nav2-rmf.xml | config/cyclonedds/hotel-nav2-rmf.xml | Unchanged, 432 bytes |
| components/transport/zenoh-router.json5 | helm/multi-robot-demo/files/zenoh-router.json5 | Unchanged, 341 bytes |
| pipelines/warehouse/mission-transfer-deck-v3.json | config/warehouse-energy/mission-transfer-deck-v3.json | Unchanged, 941 bytes |

Git supplies all four data files. [The manifest](../assets/manifest.yaml) records
their SHA-256 digests. Restore a missing file from the clone with
`git restore -- <missing-path>` and rerun `./tools/demo assets verify`.
The hotel world references Gazebo models by URI. The model files, plugins, SAM3
weights and warehouse checkpoints are outside this import. Independent retrieval
and validation of the hotel inputs remain open before Phase 2 acceptance.

The synthetic inputs in tests/fixtures.yaml come from the Phase 0 migration
workspace file docs/physical-ai-migration/phase-0/fixtures.yaml, outside the
pinned source revision. Their original SHA-256 is
`a4c05d0898747945cc609b02fcc62fc4f98e97e71d22214228ad281b010fc929`.

[Historical images](reference-images.yaml) retains the ten digest identities,
consumers and planned build targets from the research
[image inventory](https://github.com/jianrongzhang89/robots-demo-platform-openshift/blob/3dfd8c7ad84a7f27068ec4c29847abd929073864/docs/physical-ai-image-inventory.yaml).
It omits the original registry hosts. The shared robotics base will be a new
intermediate target. The inventory records evidence only and the CLI never
loads it as release values.

The source tree has no top-level license file at the pinned revision. This import
does not grant additional redistribution rights. Confirm permissions for the
research files and third-party assets before public distribution.

## Phase 2 sources

The hotel context uses the same research revision listed above. The Git tree
retains upstream subpaths inside components/hotel so each selected source can
be compared by removing that prefix. This includes the hotel scripts, config,
entrypoint, patches, demo/phase8_multilevel_trial.py, semantic costmap and its
tests, selected safety helpers, perception adapter and model server. The
[checksums](../images/inputs.lock.yaml) cover the actual build inputs.

* The four recipes adapt Containerfile.hotel-nav2-rmf,
  apps/semantic-perception/Containerfile.cpu and Containerfile.phase3, and
  apps/semantic-model-server/Containerfile. The server uses a digest-pinned
  Python base and a locked virtual environment. It has no ROS dependency.
  The PyTorch and SAM3 versions match the research recipes. The server verifies
  the archive of facebookresearch/sam3 commit
  0570b3a5be9c4e694f23d85232fb55f4a6f1f7fc before installation.
* The recovery fix under
  docs/validation/semantic-navigation/phase-8/multilevel-recovery-fix-20261111
  built the semantic costmap as an overlay and ran its C++ tests. The patrol
  recipe builds that package from the pinned research tree with testing
  enabled. The preserve-semantics behavior tree and multi-level Nav2 values
  are included. The lift payload velocity edit follows the inline edit in
  the historical build. The GUI camera patch uses the Phase 0 candidate
  revision. The exact original GUI commit remains unknown.
* The historical package list and runtime asset hashes are from
  docs/validation/warehouse-energy/phase-0/baseline-20261116.
  The November package list in images/hotel-patrol/packages.txt is comparison
  evidence. The new builder resolves a newer Jazzy package set. For example,
  the Nav2 version changed from 1.3.13 to 1.3.14. Its behavior still needs
  live validation. Version locks depend on corresponding upstream archives
  remaining available. This repository does not mirror the APT repositories.
* The two reference JPEGs are unmodified copies from
  docs/validation/semantic-navigation/phase-2/capture-pilot-v2. Their
  respective source paths were initial/initial-0000.jpg and
  tile-negative/tile-negative-0000.jpg. The associated pilot-manifest.jsonl
  records the positive and absent-target labels.
* The image records a different pre-launch mat pose and size from the
  source generator at the research revision. The original layer was read
  for comparison only. The new generator reproduces the recorded initial
  values. The entrypoint then sets the patrol pose, size and yaw. Four PNG
  files contain the ROS packaging timestamp. The normalizer changes only
  their tIME chunks and checks the complete SHA-256 of every result before
  writing it. None of these steps pulls a historical workload image.

The Linux AMD64 image checks compare the generated world, models, navigation
graph, manifests and maps against 142 original asset hashes and six runtime
map hashes. Model weights, certificates, registry logins and site-specific
deployment details remain outside the source context.
