@echo off
rem BIF risk dashboard: Bloomberg pull. Double-click this file on a Bloomberg PC.
rem Needs: Bloomberg Terminal open and logged in, and setup_bloomberg_pc.bat run once on this PC.
setlocal
cd /d "%~dp0..\.."
set "PY=%LOCALAPPDATA%\envs\bif-risk-team\Scripts\python.exe"
if not exist "%PY%" (
  echo Python environment not found at %PY%
  echo Run setup_bloomberg_pc.bat in this folder first ^(RUNBOOK.md step 2^).
  pause & exit /b 1
)

echo.
echo === Step 1: checking this PC ===
"%PY%" -W ignore::SyntaxWarning infrastructure\dashboard\check_bloomberg.py
if errorlevel 1 ( echo. & echo Not ready. Fix the [FAIL] line above, see RUNBOOK.md. & pause & exit /b 1 )

echo.
set "REPORT="
set /p REPORT=Report number (the one you were asked to run, e.g. 0): 
if "%REPORT%"=="" ( echo No report number given. & pause & exit /b 1 )
set "ASOF="
set /p ASOF=As-of date YYYY-MM-DD (press Enter for today): 
set "EXTRA="
if not "%ASOF%"=="" set "EXTRA=--as-of %ASOF%"

echo.
echo === Step 2: pulling report %REPORT% (takes a few minutes, leave this window open) ===
"%PY%" -W ignore::SyntaxWarning infrastructure\dashboard\pull_data.py %REPORT% %EXTRA%
if errorlevel 1 ( echo. & echo The pull stopped. Read the message above, see RUNBOOK.md. & pause & exit /b 1 )
echo.
pause
