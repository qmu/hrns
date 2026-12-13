# Registry identities checked on 2026-12-13. The security workflow audits the resulting images.
ARG HRNS_PROFILE=standard-http
FROM rust:1-alpine@sha256:5c7584b1eeb97b488e5124358520a0d1b00925a0a54c53b00d1175b1947430ef AS build
ARG HRNS_PROFILE
RUN cc -dumpfullversion && rustc --version
WORKDIR /src
COPY Cargo.toml Cargo.lock build.rs ./
COPY recipes/broker_http.lua recipes/ask_when_needed.lua recipes/browser.lua ./recipes/
COPY examples/goal.lua ./examples/
COPY control/vendor/moby-profiles/seccomp.json ./control/vendor/moby-profiles/
COPY src ./src
COPY lua ./lua
COPY help.txt ./
RUN case "$HRNS_PROFILE" in \
      standard-http) HRNS_FEATURES=standard,http ;; \
      standard-broker) HRNS_FEATURES=standard ;; \
      minimum-http) HRNS_FEATURES=http ;; \
      minimum-broker) HRNS_FEATURES= ;; \
      *) exit 2 ;; \
    esac && \
    cargo build --release --locked --no-default-features --features "$HRNS_FEATURES" && \
    mkdir -p /workspace /bundle/lua && chmod 1777 /workspace && \
    cp lua/core.lua lua/model.lua lua/budget_guidance.lua lua/tools.lua /bundle/lua/ && \
    case "$HRNS_PROFILE" in standard-*) \
      cp lua/memory.lua lua/compaction.lua lua/subagent.lua lua/standard.lua lua/workflow.lua /bundle/lua/ ;; \
    esac

RUN printf '%s\n' 'hrns:x:65532:65532:hrns:/workspace:/sbin/nologin' > /tmp/hrns-passwd

# No shell required for filesystem tools, Lua workflows, API, memory or subagents.
FROM scratch AS runtime
ARG HRNS_PROFILE
LABEL io.hrns.profile=$HRNS_PROFILE
COPY --from=build /src/target/release/hrns /hrns
COPY --from=build --chown=65532:65532 /workspace /workspace
COPY --from=build /tmp/hrns-passwd /etc/passwd
COPY --from=build /bundle/lua /opt/hrns/lua
COPY examples/offline.json /opt/hrns/offline.json
USER 65532:65532
WORKDIR /workspace
ENTRYPOINT ["/hrns"]
CMD ["--help"]

# Add project-specific compilers/interpreters in derived images.
FROM alpine:3.24@sha256:f59abe656b692d901e184be3445e084786602108599d2a51d229c0f5a48c71bf AS coding
ARG HRNS_PROFILE
LABEL io.hrns.profile=$HRNS_PROFILE
RUN apk add --no-cache \
      'busybox>=1.37.0-r32' 'ssl_client>=1.37.0-r32' \
      'libcrypto3>=3.5.10-r0' 'libssl3>=3.5.10-r0' \
    && addgroup -g 65532 hrns \
    && adduser -D -H -u 65532 -G hrns -h /workspace hrns
COPY --from=build /src/target/release/hrns /usr/local/bin/hrns
COPY --from=build --chown=65532:65532 /workspace /workspace
COPY --from=build /bundle/lua /opt/hrns/lua
COPY examples/offline.json /opt/hrns/offline.json
USER 65532:65532
WORKDIR /workspace
ENTRYPOINT ["hrns"]
CMD ["--help"]
