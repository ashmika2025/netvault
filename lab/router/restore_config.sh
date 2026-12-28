#!/bin/bash
set -e

SRC_FILE="/tmp/netvault_restore.conf"

if [ ! -f "$SRC_FILE" ]; then
    echo "ERROR: $SRC_FILE not found" >&2
    exit 1
fi

if ! grep -q "^hostname " "$SRC_FILE"; then
    echo "ERROR: Invalid FRR config (missing hostname)" >&2
    exit 1
fi

cp /etc/frr/frr.conf /etc/frr/frr.conf.bak 2>/dev/null || true
cp "$SRC_FILE" /etc/frr/frr.conf
chown frr:frr /etc/frr/frr.conf
chmod 640 /etc/frr/frr.conf
rm -f "$SRC_FILE"

/usr/lib/frr/frrinit.sh restart >/tmp/frr_restart.log 2>&1 </dev/null
cat /tmp/frr_restart.log
rm -f /tmp/frr_restart.log