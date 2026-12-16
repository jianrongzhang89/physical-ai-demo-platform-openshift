# Phase 2 local build record

**16 December 2026 · Local builds passed · Live OpenShift qualification pending**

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

## Evidence

| Check | Observation |
| --- | --- |
| Image builds | Four source recipes built with layer reuse disabled. No research workload image was used as a parent. All four passed checks as UID 12345. |
| Robotics | The patched lift and camera plugins loaded their library dependencies. All 1,910 installed Debian package entries matched the captured inventory. |
| Hotel | All 33 costmap checks passed. All 142 hotel assets and six lift maps matched. Non-root entrypoint preparation named the spawn vertex and reproduced the reference runtime world byte for byte. The check stops before launching the display and simulation. |
| CPU adapter | 46 unit tests and 17 ROS tests passed in the image build. The adapter has no PyTorch installation. |
| Server | 17 server tests passed. The built image imported PyTorch, torchvision and SAM3. The startup verifier read the checkpoint from a read-only mount with networking disabled and confirmed the model and shared module hashes. |
| Transport | The local mutual TLS test exchanged the two labeled JPEGs using the real HTTP client and server with a deterministic test backend. It distinguished empty and nonempty results and rejected an incorrect identity. |
| Platform | 18 platform tests passed. The HTTP smoke image still served the expected page. The binary-build test exercises context assembly and release recording with a simulated cluster backend. |
| OpenShift | Server-side dry runs accepted the binary BuildConfig, test Pod and six rendered chart resources. The cluster did not execute the build or install the release. |

The initial robotics build used live signed repositories to record the package
versions. Subsequent checks resolved the 1,244 initial APT changes from dated
archives. The OSRF step added 135 packages. The final recipe pins those
versions and checks the complete inventory. A second full build from the
finalized robotics locks remains outstanding. The adapter was rebuilt from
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

## Remaining acceptance checks

Run the OpenShift binary builds, publish to a designated registry and compare
the digests against running Pod image IDs. Provision the PVC and mutual TLS
in a fresh project. Qualify both frames with the GPU-backed SAM3 checkpoint,
including the negative identity check. An independent developer must still
confirm checkpoint access. The offline tests do not establish navigation
performance or GPU inference quality.
