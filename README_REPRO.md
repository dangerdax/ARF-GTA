# ARF-GTA verified-reuse research snapshot
This runnable snapshot was reconstructed from the GitHub tree at upstream commit 6a8e121932a56bd2a5694596be7639f4106cadd3. It is not a full repository clone/history. The original production code is unchanged.

Run with Python 3.11+ (stdlib only):
```bash
python -m unittest discover -s tests -v
python -m evaluation.inprocess_bench --nodes 512 --rounds 30 --seed 2029 --output algorithm.json
python -m evaluation.inprocess_bench --boundary DEPLOY_MULTIPROCESS --nodes 512 --rounds 6 --seed 2029 --output deployment.json
```

Validation and raw timings: validation/2026-12-17/inprocess-alg/README.md.
To apply just the source/test changes to the real repo, create a new branch at the upstream commit, then run git apply --check ARF_REUSE.patch and git apply ARF_REUSE.patch. The patch deliberately excludes historical fixtures and output artifacts. Do not merge into main before independent review.
