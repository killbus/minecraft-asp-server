#!/bin/sh
# Acquire the selected instance lease before any snapshot writes.
set -eu
SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
exec python3 -B "$SCRIPT_DIR/backup_instance.py" "$@" --path-format sh
