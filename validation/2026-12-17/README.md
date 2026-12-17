# Local reproduction — 2026-12-17

Source: original v0.2.0 ZIP (SHA-256 in research/SOURCE_PROVENANCE.md). Executed with Python 3.12.16 and Node.js 24.24.0 on the local task environment.

- tests.txt: fresh run of `python3 -m unittest discover -s tests -v` (13 passed, 0 failures).
- wire_benchmark.json: fresh run of `python3 -m relayfabric.wire_benchmark --nodes 512 4096 --output /tmp/arf-recheck.json` (successful exit).

These are local synthetic results, not field measurements or independent customer validation. Timing and gzip encoding overhead may vary with the environment. Historical logs remain in results/.
