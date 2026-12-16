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
