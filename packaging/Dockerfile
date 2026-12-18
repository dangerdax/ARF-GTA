# Engineering-only Linux x86_64 image recipe. Python deps and ARF wheel are
# hash-locked; base image, apt packages and compiler are NOT immutable.
# Build from the repository root: docker build -f packaging/Dockerfile .
FROM python:3.12-slim AS build
WORKDIR /src
RUN apt-get update && apt-get install -y --no-install-recommends build-essential && rm -rf /var/lib/apt/lists/*
COPY requirements-build.lock requirements-release.lock requirements-release.txt requirements-download.txt pyproject.toml setup.py ./
COPY packaging/dependency-lock.json packaging/dependency_gate.py packaging/reproducible_build.py packaging/check_wheel.py ./packaging/
RUN python -m pip --isolated download --index-url https://pypi.org/simple --require-hashes --only-binary=:all: -r requirements-build.lock -r requirements-release.lock --dest /wheelhouse && \
    python packaging/dependency_gate.py --wheelhouse /wheelhouse --output /tmp/dependency-evidence.json && \
    python -m venv /opt/arf-build && \
    /opt/arf-build/bin/python -m pip --isolated install --no-index --find-links /wheelhouse --require-hashes --only-binary=:all: --force-reinstall -r requirements-build.lock -r requirements-release.lock && \
    /opt/arf-build/bin/python -m pip check
COPY fusion_release ./fusion_release
COPY evaluation/download_fusion/gear.c ./evaluation/download_fusion/gear.c
RUN /opt/arf-build/bin/python packaging/reproducible_build.py --wheelhouse /wheelhouse --output /release

FROM python:3.12-slim
RUN groupadd --gid 10001 fusion && useradd --uid 10001 --gid 10001 --create-home --shell /usr/sbin/nologin fusion
COPY --from=build /wheelhouse /wheelhouse
COPY --from=build /release /release
COPY requirements-release.lock /tmp/requirements-release.lock
RUN python -m venv /opt/arf && /opt/arf/bin/python -m pip --isolated install --no-index --find-links /wheelhouse --find-links /release --require-hashes --only-binary=:all: -r /tmp/requirements-release.lock -r /release/release-wheel.lock && \
    /opt/arf/bin/python -m pip check && rm -rf /wheelhouse /tmp/requirements-release.lock
ENV PATH="/opt/arf/bin:$PATH"
USER 10001:10001
EXPOSE 8443
HEALTHCHECK --interval=30s --timeout=8s --start-period=10s --retries=3 CMD ["arf-fusion","health","--origin","https://localhost:8443","--ca","/run/fusion/ca.pem"]
ENTRYPOINT ["arf-fusion","serve","--bind","0.0.0.0","--controlled-network","--port","8443","--root","/srv/releases","--cert","/run/fusion/server.pem","--tls-key","/run/fusion/server.key","--acl","/run/fusion/acl.json"]
