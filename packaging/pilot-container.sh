#!/bin/sh
# Fixed witnessed entrypoint. No untrusted arguments or credential values in argv.
set -eu
umask 077
pin() {
    [ "${#1}" -eq 64 ] || exit 2
    case "$1" in *[!0123456789abcdef]*) exit 2;; esac
}
: "${ARF_SERVER_SPKI_SHA256:?independently pinned server identity required}"
pin "$ARF_SERVER_SPKI_SHA256"
if [ "$#" -eq 1 ] && [ "$1" = probe ]; then
    exec /opt/arf/bin/arf-fusion pilot-status --origin https://localhost:8443 \
        --ca /run/fusion/monitor/server-ca.pem --tls-spki-sha256 "$ARF_SERVER_SPKI_SHA256" \
        --client-cert /run/fusion/monitor/monitor.pem --client-key /run/fusion/monitor/monitor.key \
        --min-witness-events 0
fi
if [ "$#" -eq 1 ] && [ "$1" = serve ]; then shift; fi
[ "$#" -eq 0 ] || exit 2
[ "${ARF_CONTROLLED_NETWORK:-}" = 1 ] || exit 2
: "${ARF_ORIGIN_ID:?independent witness origin identity required}"
: "${ARF_MONITOR_SPKI_SHA256:?dedicated monitor identity required}"
pin "$ARF_MONITOR_SPKI_SHA256"
[ "$ARF_MONITOR_SPKI_SHA256" != "$ARF_SERVER_SPKI_SHA256" ] || exit 2
exec /opt/arf/bin/arf-fusion serve --pilot --monitor-spki-sha256 "$ARF_MONITOR_SPKI_SHA256" \
    --root /srv/releases --cert /run/fusion/origin/server.pem --tls-key /run/fusion/origin/server.key \
    --acl /run/fusion/origin/acl.json --client-ca /run/fusion/origin/client-ca.pem \
    --security-state /var/lib/arf-fusion-security/origin.sqlite \
    --witness-approval /run/fusion/witness/approval.json --witness-public-key /run/fusion/witness/witness.pub \
    --witness-origin-id "$ARF_ORIGIN_ID" --resource-guard --max-connections 16 --pending-connections 8 \
    --handshake-seconds 5 --header-seconds 5 --response-seconds 120 --max-requests-per-connection 64 \
    --bind 0.0.0.0 --controlled-network --port 8443
