@echo off
REM Call without dynamic arguments from scripts; caller disables delayed expansion.
setlocal
set "ASP_PYTHON_SELECTED="
set "ASP_PYTHON_SOURCE="
set "ASP_PYTHON_ERROR="
for /f "usebackq delims= eol=|" %%P in (`powershell -NoProfile -Command "$ErrorActionPreference='Stop'; [Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); try { $root=[IO.Path]::GetFullPath('..'); $pointer=[IO.Path]::Combine($root,'settings/python.path'); $source='override'; if ([Environment]::GetEnvironmentVariables().Contains('ASP_PYTHON')) { $v=$env:ASP_PYTHON } elseif (Test-Path -LiteralPath $pointer -PathType Any) { $source='pointer'; $v=[Text.UTF8Encoding]::new($false,$true).GetString([IO.File]::ReadAllBytes($pointer)); if ($v.EndsWith([string][char]13+[string][char]10)) { $v=$v.Substring(0,$v.Length-2) } elseif ($v.EndsWith([string][char]10)) { $v=$v.Substring(0,$v.Length-1) } } elseif (Test-Path -LiteralPath ([IO.Path]::Combine($root,'.venv\Scripts\python.exe')) -PathType Leaf) { $source='default'; $v=[IO.Path]::GetFullPath([IO.Path]::Combine($root,'.venv\Scripts\python.exe')) } else { $source='path'; $command=Get-Command python -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1; if (!$command) { $command=Get-Command python3 -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1 }; if (!$command) { throw 'no Python 3.11+ executable found on PATH' }; $v=$command.Source }; if (!$v -or $v -match '[\x00-\x1f\x7f\ufeff\x22]' -or $v -notmatch '^(?:[A-Za-z]:[\\/]|\\\\[^\\]+\\[^\\]+\\)' -or !(Test-Path -LiteralPath $v -PathType Leaf)) { if ($source -eq 'override') { throw 'selected ASP_PYTHON is unavailable' } elseif ($source -eq 'pointer') { throw 'selected settings/python.path is unavailable' } else { throw 'selected Python is unavailable' } }; [Console]::WriteLine($source); [Console]::WriteLine($v) } catch { [Console]::Error.WriteLine('[python] ERROR: '+$_.Exception.Message); exit 2 }"`) do (
    if not defined ASP_PYTHON_SOURCE (
        set "ASP_PYTHON_SOURCE=%%P"
    ) else if not defined ASP_PYTHON_SELECTED (
        set "ASP_PYTHON_SELECTED=%%P"
    )
)
if not defined ASP_PYTHON_SELECTED exit /b 2
set "ASP_PYTHON=%ASP_PYTHON_SELECTED%"
"%ASP_PYTHON%" -B "%~dp0python_environment.py" --root .. --mode %ASP_PYTHON_MODE%
set "ASP_PYTHON_ERROR=%errorlevel%"
endlocal & set "ASP_PYTHON=%ASP_PYTHON_SELECTED%" & set "ASP_PYTHON_SOURCE=%ASP_PYTHON_SOURCE%" & exit /b %ASP_PYTHON_ERROR%
