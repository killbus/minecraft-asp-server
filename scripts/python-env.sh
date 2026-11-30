#!/bin/sh
# Source this file, then asp_python ROOT runtime|control. Never activate/install.
asp_python() {
    _asp_root=$1
    _asp_mode=$2
    if [ "${ASP_PYTHON+x}" = x ]; then
        ASP_PYTHON_SOURCE=override
        case "$ASP_PYTHON" in
            /*|[A-Za-z]:[\\/]*) ;;
            *) echo '[python] ERROR: ASP_PYTHON must be one absolute executable path' >&2; return 2 ;;
        esac
        if [ -z "$ASP_PYTHON" ] || [ ! -f "$ASP_PYTHON" ] || [ ! -x "$ASP_PYTHON" ]; then
            echo '[python] ERROR: selected ASP_PYTHON is unavailable' >&2
            return 2
        fi
    elif [ -e "$_asp_root/settings/python.path" ] || [ -L "$_asp_root/settings/python.path" ]; then
        ASP_PYTHON_SOURCE=pointer
        ASP_PYTHON=
        if [ ! -f "$_asp_root/settings/python.path" ] || [ ! -r "$_asp_root/settings/python.path" ]; then
            echo '[python] ERROR: settings/python.path is not readable' >&2
            return 2
        fi
        IFS= read -r ASP_PYTHON < "$_asp_root/settings/python.path" || :
        ASP_PYTHON=${ASP_PYTHON%"$(printf '\r')"}
        case "$ASP_PYTHON" in
            /*|[A-Za-z]:[\\/]*) ;;
            *) echo '[python] ERROR: settings/python.path must be one absolute executable path' >&2; return 2 ;;
        esac
        if [ -z "$ASP_PYTHON" ] || [ ! -f "$ASP_PYTHON" ] || [ ! -x "$ASP_PYTHON" ]; then
            echo '[python] ERROR: selected settings/python.path is unavailable' >&2
            return 2
        fi
    elif [ -f "$_asp_root/.venv/Scripts/python.exe" ] && { case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) true;; *) false;; esac; }; then
        ASP_PYTHON_SOURCE=default
        ASP_PYTHON=$(cygpath -m "$_asp_root/.venv/Scripts/python.exe")
    elif [ -f "$_asp_root/.venv/bin/python" ]; then
        ASP_PYTHON_SOURCE=default
        ASP_PYTHON="$_asp_root/.venv/bin/python"
    else
        ASP_PYTHON_SOURCE=path
        if command -v python3 >/dev/null 2>&1; then
            ASP_PYTHON=$(command -v python3)
        elif command -v python >/dev/null 2>&1; then
            ASP_PYTHON=$(command -v python)
        else
            echo '[python] ERROR: no Python 3.11+ executable found on PATH' >&2
            return 2
        fi
        case "$(uname -s)" in
            MINGW*|MSYS*|CYGWIN*) ASP_PYTHON=$(cygpath -m "$ASP_PYTHON") ;;
            *) ASP_PYTHON=$(cd "$(dirname "$ASP_PYTHON")" && pwd -P)/$(basename "$ASP_PYTHON") ;;
        esac
        [ -f "$ASP_PYTHON" ] && [ -x "$ASP_PYTHON" ] || return 2
    fi
    export ASP_PYTHON ASP_PYTHON_SOURCE
    "$ASP_PYTHON" -B "$_asp_root/scripts/python_environment.py" --root "$_asp_root" --mode "$_asp_mode" || return 2
    ASP_PYTHON_SOURCE=override
    export ASP_PYTHON_SOURCE
}
