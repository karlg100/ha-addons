# VictoriaLogs is a static Go binary; a small Alpine base adds jq (to read
# the add-on options), tzdata (for -syslog.timezone) and CA certificates.
FROM alpine:3.21

ARG VICTORIALOGS_VERSION=1.57.0
# Set by docker buildx (amd64/arm64). Falls back to uname -m when HA builds
# the image on the device.
ARG TARGETARCH

RUN set -eux; \
    apk add --no-cache ca-certificates jq tzdata; \
    arch="${TARGETARCH:-$(uname -m)}"; \
    case "$arch" in \
      amd64|x86_64) a=amd64 ;; \
      arm64|aarch64) a=arm64 ;; \
      *) echo "Unsupported architecture: $arch" >&2; exit 1 ;; \
    esac; \
    base="https://github.com/VictoriaMetrics/VictoriaLogs/releases/download/v${VICTORIALOGS_VERSION}"; \
    tarball="victoria-logs-linux-${a}-v${VICTORIALOGS_VERSION}.tar.gz"; \
    cd /tmp; \
    wget -q "$base/$tarball"; \
    wget -q "$base/victoria-logs-linux-${a}-v${VICTORIALOGS_VERSION}_checksums.txt" -O checksums.txt; \
    grep " ${tarball}\$" checksums.txt | sha256sum -c -; \
    tar -xzf "$tarball" -C /usr/local/bin victoria-logs-prod; \
    rm -f "$tarball" checksums.txt; \
    /usr/local/bin/victoria-logs-prod -version

COPY run.sh /
RUN chmod a+x /run.sh

# Lets Supervisor see when VictoriaLogs stops accepting connections and
# restart it. A TCP check, so it keeps working with basic auth turned on.
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD nc -z 127.0.0.1 9428 || exit 1

CMD ["/run.sh"]
