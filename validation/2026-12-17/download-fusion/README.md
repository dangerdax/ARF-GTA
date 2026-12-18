# ARF-GTA Fusion: measured download research

**Decision:** GO for the integrated dual-plan downloader as experimental infrastructure. NO-GO for unique superiority over an equally optimized conventional dual-plan source, production release, or claims of Internet throughput superiority.

Original production ARF left unchanged. Work based on previously hash-verified GitHub source snapshot (upstream 6a8e121932a56bd2a5694596be7639f4106cadd3), local research/download-fusion branch. No remote push.

## Final results

| Run / scenario | Artifact bytes | Fusion wire bytes | Whole Zstd wire bytes | Reduction vs whole | Equal dual Zstd wire bytes | Fusion / equal-dual CPU ratio | Selected scheme |
|---|---:|---:|---:|---:|---:|---:|---|
| benchmark: cold_source_code | 4,194,304 | 936 | 936 | 0.00% | 936 | 0.886 | none |
| benchmark: cold_mixed_package | 4,194,304 | 2,098,845 | 2,098,845 | 0.00% | 2,098,845 | 0.708 | none |
| benchmark: cold_compressed_archive | 4,195,602 | 4,196,097 | 4,196,207 | 0.00% | 4,196,207 | 0.983 | none |
| benchmark: same_version | 4,194,304 | 3,548 | 2,098,847 | 99.83% | 3,548 | 1.078 | fixed |
| benchmark: sparse_update | 4,194,304 | 152,106 | 2,115,359 | 92.81% | 152,128 | 1.055 | fixed |
| benchmark: shifted_binary_update | 4,202,496 | 472,649 | 2,107,129 | 77.57% | 472,649 | 0.876 | cdc |
| benchmark: resume_75_percent | 4,194,304 | 529,599 | 2,098,846 | 74.77% | 529,687 | 0.957 | fixed |
| holdout: cold_source_code | 8,388,608 | 1,319 | 1,319 | 0.00% | 1,319 | 1.113 | none |
| holdout: cold_mixed_package | 8,388,608 | 4,197,232 | 4,197,232 | 0.00% | 4,197,232 | 1.130 | none |
| holdout: cold_compressed_archive | 8,391,186 | 8,391,682 | 8,391,888 | 0.00% | 8,391,888 | 1.011 | none |
| holdout: same_version | 8,388,608 | 6,038 | 4,197,232 | 99.86% | 6,038 | 1.270 | fixed |
| holdout: sparse_update | 8,388,608 | 154,617 | 4,213,707 | 96.33% | 154,639 | 1.091 | fixed |
| holdout: shifted_binary_update | 8,396,800 | 131,948 | 4,205,485 | 96.86% | 131,948 | 1.339 | cdc |
| holdout: resume_75_percent | 8,388,608 | 1,058,212 | 4,197,233 | 74.79% | 1,058,388 | 1.309 | fixed |
| actual-binary: actual_binary_cold | 4,082,768 | 2,052,424 | 2,052,424 | 0.00% | 2,052,424 | 1.033 | none |
| actual-binary: actual_binary_same_version | 4,082,768 | 4,358 | 2,052,425 | 99.79% | 4,358 | 1.129 | fixed |
| actual-binary: actual_binary_resume_75_percent | 4,082,768 | 404,748 | 2,052,424 | 80.28% | 404,748 | 0.901 | cdc |

Final verified downloads: 585; zero file-byte or frame-count mismatches. Each transfer was compared to independent original bytes. Results are medians across 5 rounds at 4 MiB, 3 rounds at 8 MiB and 3 rounds of real /usr/bin/git binary cases.

## Comparison boundaries

- Real loopback TCP between separate processes, counted application-level framed bytes, timed client and worker CPU. No WAN, TLS, OS/kernel CPU or power measurements. Wall time is local loopback elapsed time. Publication preprocessing and previous-file cache construction are recorded separately in every sample. Precomputation is eager; cost may amortize over repeated downloads but is not free. Cache construction tests seed from the same previous prefix or file, outside timed downloads.
- 9 arms: whole raw, whole gzip, whole Zstd, fixed Zstd, CDC Zstd, CDC LZ4, dual Zstd (same route policy), Fusion (minimum predicted wire bytes), Fusion balanced (illustrative decode/bandwidth priors). The dual Zstd comparator deliberately uses the same chunk-selection logic. It is an equally empowered conventional comparator, not an unrelated vendor benchmark.
- Initial pilot and balanced predecessor results are retained in pilot-benchmark.json, balanced-benchmark.json and balanced-holdout.json. Pilot methodology had a nonidentical cached prefix fraction; do not present it as directly comparable. Final prefix cutoff uses bytes of the old artifact. Balanced prior results revealed weak cold-download performance; final default network-first dual-Zstd and optional Fusion modes fixed that. Final 8 MiB seed differs from balanced predecessor seed.
- Actual binary experiment used installed Git executable, not two real Git releases; same version and interrupted resume were tested. Synthetic package edits are not a measured production software update. No user binaries or executable copies are included in this archive. No external libraries downloaded; sandbox provided zstandard and liblz4. Native C helper instead of Rust, because Rust was not available. Hermes/Arrow/DuckDB not integrated: they do not solve the measured file transfer bottleneck at this stage.

## Regression and operating limits

The final full regression log records 71 tests (63 preexisting plus 8 download tests), including SHA pin and manifest failure, corruption repair, unauthorized/wrong key failure, bounded decoding, native chunk shift reuse, exact codec transfers, verified disk-cache interruption/resume, and existing-file zero-network CLI behavior. All original tests remain unchanged.

Default research CLI uses dual_zstd because Fusion and balanced codec switching do not consistently beat an equally optimized Zstandard dual-plan source. No new fundamental algorithm or proprietary superiority claimed. Next: reduce dual-manifest metadata, bound on-disk cache and publication memory, stream large files, HTTP/QUIC and WAN shaping, real software release pairs, then verify concurrent source sharing. Only adopt additional components if they beat identical baselines.
