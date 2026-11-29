@echo off
REM Call without dynamic arguments from scripts; caller disables delayed expansion.
set "ASP_PYTHON_SELECTED="
for /f "tokens=2 delims=:" %%C in ('chcp') do set "ASP_PYTHON_CODEPAGE=%%C"
chcp 65001 >nul
for /f "usebackq delims= eol=|" %%P in (`powershell -NoProfile -Command "$ErrorActionPreference='Stop'; [Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); try { $root=[IO.Path]::GetFullPath('..'); $p=[IO.Path]::Combine($root,'settings/python.path'); if ([Environment]::GetEnvironmentVariables().Contains('ASP_PYTHON')) { $v=$env:ASP_PYTHON } elseif (Test-Path -LiteralPath $p) { $v=[Text.UTF8Encoding]::new($false,$true).GetString([IO.File]::ReadAllBytes($p)); if ($v.EndsWith([char]13+[string][char]10)) { $v=$v.Substring(0,$v.Length-2) } elseif ($v.EndsWith([string][char]10)) { $v=$v.Substring(0,$v.Length-1) } } else { $v=[IO.Path]::Combine($root,'.venv/Scripts/python.exe') }; if (!$v -or $v -match '[\x00-\x1f\x7f\ufeff\x22]' -or $v -notmatch '^(?:[A-Za-z]:[\\/]|\\\\[^\\]+\\[^\\]+\\)' -or ![IO.File]::Exists($v)) { throw 'Select one absolute Python executable via ASP_PYTHON, settings/python.path or .venv' }; [Console]::WriteLine($v) } catch { [Console]::Error.WriteLine('[python] ERROR: '+$_.Exception.Message); exit 2 }"`) do set "ASP_PYTHON_SELECTED=%%P"
chcp %ASP_PYTHON_CODEPAGE% >nul
if not defined ASP_PYTHON_SELECTED exit /b 2
set "ASP_PYTHON=%ASP_PYTHON_SELECTED%"
set "ASP_PYTHON_SOURCE=override"
"%ASP_PYTHON%" -B python_environment.py --root .. --mode %ASP_PYTHON_MODE%
exit /b %errorlevel%
