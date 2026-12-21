#!/bin/bash
set -e

HOST_UID=$(stat -c '%u' /app/config 2>/dev/null || echo 1000)
HOST_GID=$(stat -c '%g' /app/config 2>/dev/null || echo 1000)

if [ "$HOST_UID" != "0" ]; then
    usermod -u "$HOST_UID" scrobble 2>/dev/null || true
    groupmod -g "$HOST_GID" scrobble 2>/dev/null || true
fi

mkdir -p /app/runtime 2>/dev/null || true

chmod -R 775 /app/runtime /app/config 2>/dev/null || true

chown -R scrobble:scrobble /app/runtime /app/config 2>/dev/null || true

# Backups of .env hold its credentials: owner only, after the chmod above.
if [ -d /app/runtime/backups ]; then
    chmod 700 /app/runtime/backups
    find /app/runtime/backups -type f -exec chmod 600 {} + 2>/dev/null || true
fi

gosu scrobble test -f /app/config/search_overrides.json || \
    gosu scrobble sh -c 'echo "{\"_overrides\": {}, \"_blacklist\": {}}" > /app/config/search_overrides.json'

[ -d /app/.env ] && rm -rf /app/.env
[ -f /app/.env ] || touch /app/.env
chown scrobble:scrobble /app/.env 2>/dev/null || true

[ -d /app/browser.json ] && rm -rf /app/browser.json
[ -f /app/browser.json ] || echo '{}' > /app/browser.json
chown scrobble:scrobble /app/browser.json 2>/dev/null || true
chmod 664 /app/browser.json 2>/dev/null || true

if [ "${TZ:-}" = "UTC" ] && mountpoint -q /etc/localtime; then
    unset TZ
fi

exec gosu scrobble "$@"
