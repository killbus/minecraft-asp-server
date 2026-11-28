@echo off
setlocal EnableExtensions DisableDelayedExpansion
python -B "%~dp0backup_instance.py" %* --path-format cmd
exit /b %errorlevel%
