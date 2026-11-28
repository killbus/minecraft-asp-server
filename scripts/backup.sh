#!/bin/sh
# Route declared backups through the live owner or offline deployment/root leases.
set -eu
SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
exec python3 -B "$SCRIPT_DIR/backup_instance.py" "$@" --path-format sh
