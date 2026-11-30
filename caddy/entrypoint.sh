#!/bin/sh
# Monta a lista de sites a partir de HTTPS_HOSTS (ex.: "192.168.0.8,localhost")
set -e
HOSTS="${HTTPS_HOSTS:-localhost,127.0.0.1}"

CADDY_SITES=""
for host in $(echo "$HOSTS" | tr ',' ' '); do
    CADDY_SITES="${CADDY_SITES:+$CADDY_SITES, }https://${host}:443"
done
DEFAULT_SNI="$(echo "$HOSTS" | cut -d',' -f1 | tr -d ' ')"

export CADDY_SITES DEFAULT_SNI
echo ">> HTTPS para: $HOSTS"
exec caddy run --config /etc/caddy/Caddyfile --adapter caddyfile
