# Engineering-only Linux image recipe. Base tag is not immutable provenance.
# Build from the repository root: docker build -f packaging/Dockerfile .
FROM python:3.12-slim AS build
WORKDIR /src
RUN apt-get update && apt-get install -y --no-install-recommends build-essential && rm -rf /var/lib/apt/lists/*
COPY requirements-build.lock requirements-release.lock pyproject.toml setup.py ./
RUN python -m pip install --no-cache-dir -r requirements-build.lock
COPY fusion_release ./fusion_release
COPY evaluation/download_fusion/gear.c ./evaluation/download_fusion/gear.c
RUN python -m pip wheel --wheel-dir /wheelhouse -r requirements-release.lock && python -m pip wheel --no-build-isolation --no-deps --wheel-dir /wheelhouse .

FROM python:3.12-slim
RUN groupadd --gid 10001 fusion && useradd --uid 10001 --gid 10001 --create-home --shell /usr/sbin/nologin fusion
COPY --from=build /wheelhouse /wheelhouse
RUN python -m pip install --no-index --find-links /wheelhouse arf-gta-fusion==0.1.0a20 && rm -rf /wheelhouse
USER 10001:10001
EXPOSE 8443
HEALTHCHECK --interval=30s --timeout=8s --start-period=10s --retries=3 CMD ["arf-fusion","health","--origin","https://localhost:8443","--ca","/run/fusion/ca.pem"]
ENTRYPOINT ["arf-fusion","serve","--bind","0.0.0.0","--controlled-network","--port","8443","--root","/srv/releases","--cert","/run/fusion/server.pem","--tls-key","/run/fusion/server.key","--acl","/run/fusion/acl.json"]
