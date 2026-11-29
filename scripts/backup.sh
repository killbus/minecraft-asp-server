#!/bin/sh
# Route declared backups through the live owner or offline deployment/root leases.
set -eu
SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
. "$SCRIPT_DIR/python-env.sh"
asp_python "$(cd "$SCRIPT_DIR/.." && pwd)" runtime
exec "$ASP_PYTHON" -B "$SCRIPT_DIR/backup_instance.py" "$@" --path-format sh
