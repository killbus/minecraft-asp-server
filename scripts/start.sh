#!/usr/bin/env bash
# Direct Paper handoff. Save/runtime/backup validation is centralized in
# serverctl; the JVM then owns the foreground TTY and final exit status.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
INSTANCE_NAME=""
while [ "$#" -gt 0 ]; do
    case "$1" in
        --world)
            echo "[start] ERROR: --world is retired; one instance now owns exactly one native save (per-world per-instance). Select a whole instance instead: --instance ID" >&2
            exit 2
            ;;
        --world=*)
            echo "[start] ERROR: --world is retired; one instance now owns exactly one native save (per-world per-instance). Select a whole instance instead: --instance ID" >&2
            exit 2
            ;;
        --instance)
            if [ "$#" -lt 2 ] || [ -n "$INSTANCE_NAME" ] || ! [[ "$2" =~ ^[a-z0-9][a-z0-9_-]*$ ]]; then
                echo "[start] ERROR: --instance requires one lowercase instance ID" >&2
                exit 2
            fi
            INSTANCE_NAME="$2"
            shift 2
            ;;
        *)
            echo "[start] ERROR: usage: scripts/start.sh [--instance ID]" >&2
            exit 2
            ;;
    esac
done
. "$SCRIPT_DIR/python-env.sh"
asp_python "$(cd "$SCRIPT_DIR/.." && pwd)" runtime
ARGS=(run)
if [ -n "$INSTANCE_NAME" ]; then ARGS+=("$INSTANCE_NAME"); fi
exec "$ASP_PYTHON" -B "$SCRIPT_DIR/serverctl.py" "${ARGS[@]}"
