# Python for the shipper, the OpenSSH client to reach the devices, tzdata to
# read their local-time timestamps. No pip packages.
FROM alpine:3.21

RUN apk add --no-cache openssh-client-default openssh-keygen python3 tzdata

COPY shipper.py /shipper.py

# Healthy while the shipper process is alive; it reconnects devices itself.
HEALTHCHECK --interval=60s --timeout=5s --start-period=30s --retries=3 \
  CMD pgrep -f /shipper.py >/dev/null || exit 1

CMD ["python3", "-u", "/shipper.py"]
