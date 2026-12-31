#!/bin/sh
# The disk of the host is mounted when the container starts and can belong to root. Hand it to the ordinary user once,
# then run the server as that user, never as root.
set -e
if [ "$(id -u)" = "0" ]; then
  mkdir -p /data/uploads /data/backups
  [ "$(stat -c %u /data)" = "10001" ] || chown -R 10001:10001 /data
  chown 10001:10001 /data/uploads /data/backups
  exec setpriv --reuid=10001 --regid=10001 --clear-groups env HOME=/home/app "$@"
fi
exec "$@"
