#!/bin/sh
# Serve deployment public/packs at the fixed /packs/ URL prefix.
set -eu
SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
. "$SCRIPT_DIR/python-env.sh"
asp_python "$(cd "$SCRIPT_DIR/.." && pwd)" runtime
# Git Bash must not rewrite a URL prefix into an installation-directory path.
case "$(uname -s)" in
    MINGW*|MSYS*|CYGWIN*)
        _prefix_next=0
        for _argument in "$@"; do
            if [ "$_prefix_next" -eq 1 ]; then
                MSYS2_ARG_CONV_EXCL="${MSYS2_ARG_CONV_EXCL:+$MSYS2_ARG_CONV_EXCL;}$_argument"
                export MSYS2_ARG_CONV_EXCL
            fi
            _prefix_next=0
            case "$_argument" in
                --prefix) _prefix_next=1 ;;
                --prefix=*) MSYS2_ARG_CONV_EXCL="${MSYS2_ARG_CONV_EXCL:+$MSYS2_ARG_CONV_EXCL;}--prefix="; export MSYS2_ARG_CONV_EXCL ;;
            esac
        done ;;
esac
exec "$ASP_PYTHON" -B "$SCRIPT_DIR/serve_packs.py" "$@"
