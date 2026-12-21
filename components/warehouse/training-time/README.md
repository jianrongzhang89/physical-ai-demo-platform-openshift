# Training-time transfer-deck code (frozen)

The exact code that produced the deployed v3 checkpoint (research pipeline
run `85c85bc1-2f16-4761-a6b1-6ab324f40ae6`, 30 November 2026).

Extracted from the cluster ConfigMap `mission-deck-code-2483105fa51a84c1`
in `warehouse-energy` and digest-verified: the six files hash to
`2483105fa51a84c11b22b0c7ef0c2bce666551abdb8496d7d79bfe60e5e0d663`,
matching `code_sha256` recorded in the research run record.

This differs from `components/warehouse/training/` (the current research
working copy): `model.py` gained CUDA support, and `train.py` /
`deck_model.py` were also modified after the original training. The
serving stack requires the training-time `model.py` (`04aa5704...`), so
this frozen copy is load-bearing for Phase 6 reproduction and beyond.

`protocol.json` is the frozen reference protocol
(`config/warehouse-energy/mission-transfer-deck-v3.json`,
sha256 `f01b0790...`).
