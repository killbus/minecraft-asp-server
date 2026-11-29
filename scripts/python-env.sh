#!/bin/sh
# Source this file, then asp_python ROOT runtime|control. Never activate/install.
asp_python() {
    _asp_root=$1
    _asp_mode=$2
    ASP_PYTHON_SOURCE=override
    if [ "${ASP_PYTHON+x}" != x ]; then
        if [ -e "$_asp_root/settings/python.path" ] || [ -L "$_asp_root/settings/python.path" ]; then
            ASP_PYTHON_SOURCE=pointer
            ASP_PYTHON=
            if [ ! -f "$_asp_root/settings/python.path" ] || [ ! -r "$_asp_root/settings/python.path" ]; then
                echo '[python] ERROR: settings/python.path is not readable' >&2
                return 2
            fi
            IFS= read -r ASP_PYTHON < "$_asp_root/settings/python.path" || :
            ASP_PYTHON=${ASP_PYTHON%"$(printf '\r')"}
        else
            ASP_PYTHON_SOURCE=default
            case "$(uname -s)" in
                MINGW*|MSYS*|CYGWIN*) ASP_PYTHON=$(cygpath -m "$_asp_root/.venv/Scripts/python.exe") ;;
                *) ASP_PYTHON="$_asp_root/.venv/bin/python" ;;
            esac
        fi
    fi
    case "$ASP_PYTHON" in
        /*|[A-Za-z]:[\\/]*) ;;
        *) echo '[python] ERROR: select one absolute Python executable via ASP_PYTHON, settings/python.path or .venv' >&2; return 2 ;;
    esac
    if [ ! -f "$ASP_PYTHON" ] || [ ! -x "$ASP_PYTHON" ]; then
        echo '[python] ERROR: selected Python is unavailable; prepare .venv or settings/python.path explicitly' >&2
        return 2
    fi
    export ASP_PYTHON ASP_PYTHON_SOURCE
    "$ASP_PYTHON" -B "$_asp_root/scripts/python_environment.py" --root "$_asp_root" --mode "$_asp_mode" || return 2
    ASP_PYTHON_SOURCE=override
    export ASP_PYTHON_SOURCE
}
