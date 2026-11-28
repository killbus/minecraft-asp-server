#!/usr/bin/env bash
# Foreground Paper lifecycle owner. Save/runtime/backup validation is centralized
# in serverctl; the owner preserves the child exit status and serialized console.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
WORLD_NAME=""
INSTANCE_NAME=""
while [ "$#" -gt 0 ]; do
    case "$1" in
        --world)
            if [ "$#" -lt 2 ] || [ -n "$WORLD_NAME" ] || ! [[ "$2" =~ ^[A-Za-z0-9_-]+$ ]]; then
                echo "[start] ERROR: --world requires one directory name using ASCII letters, digits, _ or -" >&2
                exit 2
            fi
            WORLD_NAME="$2"
            shift 2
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
            echo "[start] ERROR: usage: scripts/start.sh [--instance ID] [--world NAME]" >&2
            exit 2
            ;;
    esac
done
if ! command -v python3 >/dev/null 2>&1; then
    echo "[start] ERROR: python3 is required for lifecycle ownership" >&2
    exit 2
fi
ARGS=(run)
if [ -n "$INSTANCE_NAME" ]; then ARGS+=("$INSTANCE_NAME"); fi
if [ -n "$WORLD_NAME" ]; then ARGS+=("--world=$WORLD_NAME"); fi
exec python3 -B "$SCRIPT_DIR/serverctl.py" "${ARGS[@]}"
