@echo off
rem One-time setup on a Bloomberg PC: Python environment + packages + Bloomberg API (blpapi).
rem The environment lives outside OneDrive, in %LOCALAPPDATA%\envs\bif-risk-team (one per PC).
setlocal
cd /d "%~dp0..\.."
set "ENV=%LOCALAPPDATA%\envs\bif-risk-team"
set "PY=%ENV%\Scripts\python.exe"
set "BLP=https://blpapi.bloomberg.com/repository/releases/python/simple/"

if exist "%PY%" ( echo Environment already exists: %ENV% & goto install )
set "UV=%USERPROFILE%\.local\bin\uv.exe"
if not exist "%UV%" for %%U in (uv.exe) do set "UV=%%~$PATH:U"
if exist "%UV%" (
  echo Creating the environment with uv...
  "%UV%" venv --python 3.13 --seed "%ENV%" || goto fail
) else (
  echo Creating the environment with Python...
  py -3 -m venv "%ENV%" 2>nul || python -m venv "%ENV%" || goto fail
)

:install
echo Installing packages (a few minutes)...
"%PY%" -m pip install --upgrade pip >nul
"%PY%" -m pip install -r requirements.txt || goto fail
"%PY%" -m pip install --index-url=%BLP% blpapi || goto fail
echo.
"%PY%" -W ignore::SyntaxWarning -c "import blpapi; print('blpapi', blpapi.__version__, 'installed')" || goto fail
echo.
echo Setup done. Next: open and log in to the Bloomberg Terminal, then double-click run_pull.bat.
pause & exit /b 0

:fail
echo.
echo Setup failed (message above). If Python is missing, install Python 3.13 from Company Portal / python.org,
echo or ask IT, then run this again. See RUNBOOK.md step 2.
pause & exit /b 1
