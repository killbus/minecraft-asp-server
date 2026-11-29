@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "SCRIPT_DIR=%~dp0"
pushd "%SCRIPT_DIR%" || exit /b 2
set "ASP_PYTHON_MODE=runtime"
call .\python-env.cmd
set "PYTHON_RESULT=%errorlevel%"
popd
if not "%PYTHON_RESULT%"=="0" exit /b 2
"%ASP_PYTHON%" -B "%SCRIPT_DIR%backup_instance.py" %* --path-format cmd
exit /b %errorlevel%
