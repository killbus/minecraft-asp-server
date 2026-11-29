@echo off
REM Foreground Paper lifecycle owner; retain -pause and propagate final exit.
setlocal EnableExtensions DisableDelayedExpansion
set "SCRIPT_DIR=%~dp0"
set "WORLD_NAME="
set "INSTANCE_NAME="
set "PAUSE_ON_EXIT="
:parse_args
set "ARGUMENT=%~1"
if defined ARGUMENT goto :parse_argument
if "%1"=="" goto :args_done
goto :usage
:parse_argument
if /i "%~1"=="-pause" (
    set "PAUSE_ON_EXIT=1"
    shift
    goto :parse_args
)
if "%~1"=="--instance" goto :instance_arg
if not "%~1"=="--world" goto :usage
if defined WORLD_NAME goto :usage
set "WORLD_NAME=%~2"
powershell -NoProfile -Command "if ($env:WORLD_NAME -cmatch '\A[A-Za-z0-9_-]+\z') { exit 0 } else { exit 2 }"
if errorlevel 1 goto :usage
shift
shift
goto :parse_args
:instance_arg
if defined INSTANCE_NAME goto :usage
set "INSTANCE_NAME=%~2"
powershell -NoProfile -Command "if ($env:INSTANCE_NAME -cmatch '\A[a-z0-9][a-z0-9_-]*\z') { exit 0 } else { exit 2 }"
if errorlevel 1 goto :usage
shift
shift
goto :parse_args
:usage
echo [start] ERROR: usage: scripts\start.cmd [--instance ID] [--world NAME] [-pause] 1>&2
exit /b 2
:args_done
pushd "%SCRIPT_DIR%" || exit /b 2
set "ASP_PYTHON_MODE=runtime"
call .\python-env.cmd
set "PYTHON_RESULT=%errorlevel%"
popd
if not "%PYTHON_RESULT%"=="0" exit /b 2
set "WORLD_ARGS="
if defined WORLD_NAME set "WORLD_ARGS=--world=%WORLD_NAME%"
"%ASP_PYTHON%" -B "%SCRIPT_DIR%serverctl.py" run %INSTANCE_NAME% %WORLD_ARGS%
set "EXITCODE=%errorlevel%"
echo.
echo [start] Server exited (code %EXITCODE%).
if defined PAUSE_ON_EXIT pause
endlocal & exit /b %EXITCODE%
