# Qualified a22 Python release build

The hash-locked qualification path supports **glibc Linux x86_64, CPython
3.11, 3.12 and 3.13**. Other platforms are not qualified by these locks.
The manifest was generated from the version-specific official PyPI JSON
responses and the complete bytes of every listed, non-yanked wheel were
downloaded, SHA-256/size checked and compared to its wheel metadata.
The 17 approved wheels cover four runtime and four build/tool dependencies.
`packaging` is explicitly pinned because wheel requires it. A pinned pip
is installed inside a fresh build environment using the runner's bootstrap pip.

## No unreviewed dependency inputs

- Treat `packaging/dependency-lock.json` and its associated requirements
  files as reviewed source-control trust inputs. Do not refresh their hashes
  automatically from an index or approve a package solely because it has a
  matching hash. Review its version, source, license and advisory history.
- Only non-yanked platform-compatible binary wheels are approved. There is
  no fallback to arbitrary source distributions or build isolation.
- The gate checks manifest/lock consistency, project runtime/build metadata,
  a complete one-wheel-per-package wheelhouse, file hashes/sizes and root
  wheel distribution metadata. Pip independently enforces all hashes and
  resolves the dependency graph. The legacy requirements files also use
  hash locks. Direct `pip install .` is not a qualified release build.
- GitHub Actions used in release CI are full upstream commit SHAs obtained
  from successful a21 run 50363657458 and verified in the upstream repos.
  Workflow checkout does not persist credentials; PR CI remains read-only.

## Build and verify

Use a clean source checkout and a fresh working directory. The runner's
bootstrap Python, pip, GCC and OS package manager are pre-existing trust
inputs.

```sh
wheelhouse="$(mktemp -d)"
buildenv="$(mktemp -d)"
output="$(mktemp -d)"
python -m pip --isolated download --index-url https://pypi.org/simple \
  --require-hashes --only-binary=:all: \
  -r requirements-build.lock -r requirements-release.lock --dest "$wheelhouse"
python packaging/dependency_gate.py --wheelhouse "$wheelhouse" \
  --output "$output/dependencies.json"
python -m venv "$buildenv"
"$buildenv/bin/python" -m pip --isolated install --no-index \
  --find-links "$wheelhouse" --require-hashes --only-binary=:all: \
  --force-reinstall -r requirements-build.lock -r requirements-release.lock
"$buildenv/bin/python" -m pip check
"$buildenv/bin/python" packaging/reproducible_build.py \
  --wheelhouse "$wheelhouse" --output "$output/release" \
  --source-ref "$(git rev-parse HEAD)"
"$buildenv/bin/python" packaging/reproducible_build.py \
  --wheelhouse "$wheelhouse" --output "$output/release" --verify-only \
  --source-ref "$(git rev-parse HEAD)"
```

The build script copies exact reviewed source files to two separate clean
directories, fixes SOURCE_DATE_EPOCH, compiler flags and PYTHONHASHSEED,
disables pip index resolution and build isolation, and rejects unequal wheel
bytes. It produces a wheel, a SHA-256-pinned release requirement and an
unsigned JSON record of source/recipe hashes, dependency wheels, compiler
and Python/tool versions, both build hashes and the checkout reference.
Install the runtime lock and generated release lock together with
`--require-hashes --only-binary=:all: --no-index` in a separate fresh venv.
CI checks the installed wheel and emits a scoped CycloneDX SBOM containing
the approved input wheel hashes and all output checksums.

A matching digest establishes identity against the approved input, not
publisher trust, vulnerability absence or builder identity. The evidence is
**unsigned** and not an independently authenticated provenance attestation;
someone who replaces both the evidence and the artifact can forge a matching
record. Reproducibility is same-host/toolchain, not a hermetic cross-runner
claim. The runner image, bootstrap pip, compiler/OS packages and Docker base
tag are not cryptographically locked. Docker recipe follows the hash path
but still needs a real container build/runtime and image/native vulnerability
scan. Independently authenticated provenance on a reviewed release ref,
signature verification, protected signing policy, ongoing vulnerability
monitoring and native dependency inventory remain release gates.
