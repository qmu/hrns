# Optional task tools. The hrns parent and worker remain Rust with embedded Lua.
FROM debian:bookworm-slim AS duckdb-download
ARG DUCKDB_VERSION=1.4.5
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl unzip \
 && architecture="$(dpkg --print-architecture)" \
 && case "$architecture" in \
      amd64) digest=ff4ef9ec59fe3e1a1f3dd1004c6218d1fd59c0533c185c968c4403fd0240d02b ;; \
      arm64) digest=c6d1c19631bb4d7a2a5dcf30586d888e167ce6fb22396060110c7a32e2bfc298 ;; \
      *) echo "unsupported architecture: $architecture" >&2; exit 1 ;; \
    esac \
 && curl --fail --location --silent --show-error \
      "https://github.com/duckdb/duckdb/releases/download/v${DUCKDB_VERSION}/duckdb_cli-linux-${architecture}.zip" \
      --output /tmp/duckdb.zip \
 && echo "$digest  /tmp/duckdb.zip" | sha256sum --check --status \
 && mkdir -p /opt/duckdb && unzip -q /tmp/duckdb.zip -d /opt/duckdb \
 && test -x /opt/duckdb/duckdb

FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
      busybox-static ca-certificates chromium poppler-utils \
 && rm -rf /var/lib/apt/lists/*
COPY --from=duckdb-download /opt/duckdb/duckdb /usr/local/bin/duckdb
RUN useradd -u 65532 -m agent
USER 65532:65532
WORKDIR /workspace
