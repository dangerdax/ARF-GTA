# a22 supply-chain qualification evidence

Base a21 head: `f260496326049deb0c5200da01c0aa094ae5ff89`; green remote
matrix run 50363657458. Local checkout reconstructed from the previous
a21 source and the exact changed files; CI validates exact GitHub tree.

- Official version-specific PyPI JSON metadata selected 17 non-yanked
  wheels (eight pinned packages, including pip and packaging). Each
  downloaded file matched the published SHA-256, size and root wheel
  distribution identity. Reviewed manifest: `packaging/dependency-lock.json`.
- Three resolver target selections (CPython 3.11/3.12/3.13 x86_64) each
  selected eight reviewed wheels from the pre-verified local wheel pool.
  Raw reports: `selector-11.json`, `selector-12.json`, `selector-13.json`.
  Target selection is not proof of executing all three interpreters.
- A fresh CPython 3.12.16 venv installed the eight selected packages by hash
  with no index; pip check passed. Real one-byte mutation in pycparser wheel
  denied by both independent gate and pip. One-byte mutation in generated
  ARF wheel denied by build-evidence verification.
- Four clean local builds (two initial, two final after adding recipe hash
  verification) produced the same a22 candidate SHA-256:
  `06efabea8860cdefc95349e7e8f9e1f321acc910acbaaccbc5e54d2d3c6ba569`.
  Final unsigned source/recipe/dependency/build record:
  `local-build-evidence.json`.
- Full regression in locked local build venv: **264/264 passed** (87.304 s).
  Eight new supply-chain tests. Hash-pinned fresh runtime installation,
  pip check, existing installed smoke tests, seven installed a21 scanner
  tests, SBOM with dependency wheel hashes, and output checksum checks passed.
- Version-specific PyPI responses listed no advisories for the eight
  exact versions in this check (2026-12-18); recorded in
  `pypi-advisories.json`. This is a scoped metadata observation, not
  a comprehensive vulnerability or native binary/OS scan.

The CI job enforces the same dependency integrity and two-build equality
gates on every qualified Python version. Docker recipe is updated but
no Docker daemon is available in this local environment; image qualification
is outstanding. Neither the checked hashes nor local unsigned provenance
are evidence of independent certification, signed publisher identity or
production availability.
