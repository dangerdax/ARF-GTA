# ARF-GTA Fusion: verified adaptive downloads (research prototype)

A file delivery experiment, not a released or public Internet download manager.
It builds on the ARF research snapshot, leaving production relayfabric/ unchanged.
It selects whole-file delivery, fixed-size chunks, or native content-defined
chunks; verifies a publisher-authenticated manifest, every retrieved/reused
chunk, and the independently pinned complete file SHA-256. It never executes
downloaded files.

## Quick start (Linux / WSL)

Requirements: Python 3.11+, C compiler, system liblz4 (liblz4.so.1), and
zstandard==0.25.0 (tested version). The native helper is built locally;
the archive intentionally contains source rather than a machine-specific .so.

    python -m pip install -r requirements-download.txt
    python -m evaluation.download_fusion.cli build-native
    python -m unittest discover -s tests -v

Example local transfer in one shell. Use a trusted release SHA-256 pin; for this
local demonstration, compute it from the original artifact. Never share the key.

    export ARF_DOWNLOAD_KEY="$(python -c 'import secrets;print(secrets.token_hex(32))')"
    export ARF_DOWNLOAD_TOKEN="$(python -c 'import secrets;print(secrets.token_hex(24))')"
    # Replace example.bin with a real file you own and want to transfer.
    python -m evaluation.download_fusion.cli serve example.bin --port 8765 &
    SERVER_PID=$!
    PIN="$(sha256sum example.bin | cut -d' ' -f1)"
    python -m evaluation.download_fusion.cli get copy.bin --sha256 "$PIN" --port 8765 --cache .arf-download-cache
    cmp example.bin copy.bin
    kill "$SERVER_PID"

Default server mode is dual_zstd: both chunking schemes and a full Zstandard
path, with minimum predicted wire-byte routing. The broader fusion mode adds
per-chunk raw/LZ4/Zstandard selection; fusion_balanced uses illustrative
bandwidth/decode priors for a latency-oriented policy. The benchmark found no
consistent advantage of the broader codecs over the same dual-plan
Zstandard baseline, so that more complex policy is opt-in.

For updates, get to the same output filename or pass --previous prior.bin
to seed both chunk layouts from the previous software. An exact existing
output matching the trusted digest needs no server contact. Use
--chunks-only to choose stable CDC boundaries on the adaptive/default
server modes when resumability is more important than cold-transfer overhead.
Verified chunks are stored individually in the local cache; interrupted full
transfers do not retain partial bytes. The complete output is atomically
replaced only when exact verification passes.

## Re-run the experiments

    python -m evaluation.download_fusion.bench --size-mib 4 --rounds 5 --seed 3041 --output benchmark.json
    python -m evaluation.download_fusion.bench --size-mib 8 --rounds 3 --seed 3043 --output holdout.json
    python -m evaluation.download_fusion.bench --artifact /usr/bin/git --rounds 3 --seed 3044 --output actual-binary.json

See validation/2026-12-17/download-fusion/README.md for measured results and
raw samples. The --link-mbps flag is a policy input, not link emulation.
The artifact flag accepts a local file up to 64 MiB.

## Safety and scope

Loopback-only TCP; no HTTPS/TLS, remote origin fetching, CDN, public service,
package-manager integration, or production release-signature PKI. HMAC is
shared-key authentication in a controlled sandbox; the pin must be obtained
independently from a trusted release source. The running server retains one
artifact and precomputed candidate streams in memory: the 64 MiB cap is a
research limit, not a maximum production capability. Cache growth/eviction,
streaming very large files, HTTP/QUIC transport, concurrent consumers,
multi-source freshness and production-grade credential management remain
future work. A previous cached file is only a hint: verified chunk hashes
and the whole-file pin govern what can be returned. The cache is locally
trusted for path/storage operations; no arbitrary file execution.
