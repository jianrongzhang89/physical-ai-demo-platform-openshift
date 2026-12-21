# Phase 2 build and qualification record

**17 December 2026: live GPU serving passed on the build site.** The
[adapter probe](evidence/phase-2-20261217/qualification.json) verified both
labeled frames and rejected a mismatched checkpoint identity. All four
[candidate image references](evidence/phase-2-20261217/images.yaml) were
verified on Quay. Independent developer access to the checkpoint remains open.

## OpenShift builds, 17 December 2026 UTC

Four native Linux AMD64 binary builds passed with the build cache disabled.
The image inputs came from commit `7cdf1d5`. The hotel build used the
verified robotics base by digest. Each build digest matched the ImageStreamTag
and the image ID of the non-root Pod used for its startup checks.

| Target | OpenShift manifest digest | Quay readback |
| --- | --- | --- |
| hotel-patrol | sha256:73d686fb73c47e61ad519ba2915624c47d2bde12f596bbe881128acfff82116f | Verified |
| robotics-base | sha256:19acecb25b766d966144347bd79e98eb38cc5b49dbee9159018cf5f494aa732e | Verified |
| sam3-adapter | sha256:5ce196d73a3f6bda19d854511c7abcfca9bec026b1d229db9b33d265eea6f5b2 | Verified |
| sam3-server (initial build) | sha256:522168fdf3389cc15850c97997523cfbbc67e6a9598e5c742d06c2435de43460 | Verified |

The package inventory matched the finalized robotics lock. All 33 costmap
tests passed. The hotel check verified assets and compared the prepared
world against its expected SHA-256. The server imported the CUDA 12.8
runtime and SAM3 without model weights baked into the image.

The ignored `out/live/release/integrated` directory contains the four
references, deployment values, checks, inventories and model identity.
The sibling `builds.json` records the build names and completion times.
Quay verification compares the manifest bytes fetched by tag and by digest.

## Local builds, 16 December 2026

These are Podman manifest digests for Linux AMD64 images built on an ARM64
Mac using emulation. Local digests are comparison evidence. Use only registry
readback digests in a published release. The [guide](phase-2.md) describes how
to generate that release and qualify it.

| Image | Local manifest digest |
| --- | --- |
| hotel-patrol | sha256:0606f3287a2b3aebfe25bdecd459426de33c45521507d04a69ef6b3a4b654cac |
| robotics-base | sha256:34e4b70810e34b893fdd06f1a3b2b01edd494b6fa3726ffdf0066d6b459fd593 |
| sam3-adapter | sha256:5498869ba6e85eaa55b529047defeba07ff8559c032802d3107f2c9abd34fed9 |
| sam3-server | sha256:cfafda82dfa1250222001fbc2be677fbce74ee8ef08b0c7cace87196c51852f2 |

## Local evidence, 16 December 2026

| Check | Observation |
| --- | --- |
| Image builds | Four source recipes built with layer reuse disabled. No research workload image was used as a parent. All four passed checks as UID 12345. |
| Robotics | The patched lift and camera plugins loaded their library dependencies. All 1,910 installed Debian package entries matched the captured inventory. |
| Hotel | All 33 costmap checks passed. All 142 hotel assets and six lift maps matched. Non-root entrypoint preparation named the spawn vertex and reproduced the reference runtime world byte for byte. The check stops before launching the display and simulation. |
| CPU adapter | 46 unit tests and 17 ROS tests passed in the image build. The adapter has no PyTorch installation. |
| Server | 17 server tests passed. The built image imported PyTorch, torchvision and SAM3. The startup verifier read the checkpoint from a read-only mount with networking disabled and confirmed the model and shared module hashes. |
| Transport | The local mutual TLS test exchanged the two labeled JPEGs using the real HTTP client and server with a deterministic test backend. It distinguished empty and nonempty results and rejected an incorrect identity. |
| Platform | 18 platform tests passed. The HTTP smoke image still served the expected page. The binary-build test exercises context assembly and release recording with a simulated cluster backend. |
| OpenShift | Server-side dry runs accepted the binary BuildConfig, test Pod and six rendered chart resources. The December 16 check was admission-only; the December 17 native builds and live installation are recorded separately. |

The initial robotics build used live signed repositories to record the package
versions. Subsequent checks resolved the 1,244 initial APT changes from dated
archives. The OSRF step added 135 packages. The final recipe pins those
versions and checks the complete inventory. The subsequent OpenShift build
verified the finalized robotics locks. The adapter was rebuilt from
the signed snapshots. These results establish functional checks on one host,
without a claim of identical digests across independent builds.

The standalone asset generator used pinned upstream inputs. A read-only
comparison with one layer of the original patrol image explained the
initial red mat pose difference. No file from that layer was included in
a build. See [source notes](imports.md) for the texture timestamps and GUI pin.

The ignored directory `out/phase2-local` on the build host contains the
local image IDs, expected SAM3 identity, values, four CycloneDX inventories,
input locks and test summaries. Its localhost references cannot be pulled
by a fresh cluster. New builds will have their own evidence directories.

## Live serving, 17 December 2026 UTC

The interrupted checkpoint was a matching prefix. After comparing its
SHA-256 with the same prefix of the verified local file, the operator sent
the remaining 91,309,473 bytes. The complete 3,450,062,241-byte file on the
PVC matched `9999e2341ceef5e136daa386eecb55cb414446a00ac2b55eb2dfd2f7c3cf8c9e`.
The installer verified it again on a read-only mount before provisioning TLS.
The server image was mirrored from inside the build cluster, with digest
preservation. All four original Quay tags and digest references read back
the same manifest bytes as the corresponding OpenShift digests.

**First installation (chart 0.1.0): failed qualification.** SAM3 loaded the
checkpoint on an A10G and returned HTTP 200 for both local health probes.
The injected `kube-rbac-proxy` could not bind port 8443, so the predictor
Pod and InferenceService did not become Ready. The failed install was
removed and the verified PVC retained. No qualification report was issued.

**Correction:** chart 0.2.0 and the updated server use 8090 inside the Pod
for the mutually authenticated model listener. Clients still use the private
Service on 8443. The platform authorization proxy keeps its own port. The
corrected server passed both no-cache builds and non-root startup checks:

| Builder | Corrected server manifest |
| --- | --- |
| OpenShift AMD64 and Quay readback | `sha256:642e7d42ab720bf38333795206bc3a9863009592fd0cf9a1e80e368c299a4073` |
| Podman Linux AMD64 (emulated) | `sha256:2ccbd90e9e8433b3bf2191e078be506cada4b41b11132fcc8a8c24b18d474839` |

**Second installation (chart 0.2.0): passed.** `sam3-model-serving` became
Ready at 14:57:21 UTC. The model, agent and authorization proxy were all
Ready, with zero restarts. There was no public Route, Ingress or HTTPRoute.
The CPU adapter called the private Service over mTLS from a separate project:
1,406 target pixels on `initial.jpg`, zero on `tile-negative.jpg`, and the
deliberately wrong checkpoint identity was rejected. The probe verified the
running server and adapter image IDs. The serving release and verified PVC
were retained for the Phase 3 hotel patrol.

The full candidate records are under `out/live/port-fix-candidate/{integrated,external}`
on the build host. Only `sam3-server` was rebuilt; each directory records the
original lock for the other three images and the corrected lock for the server.
The live probe used the integrated registry; the external release passed tag
and digest readback and offline chart verification. The regression checks
passed: 22 platform tests, 46 adapter tests and 17 server tests.
