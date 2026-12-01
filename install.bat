@echo off
setlocal EnableExtensions
title Installing requirements
echo ============================================
echo   Installing everything needed
echo ============================================
echo.

echo [1/4] Looking for Python...
call :find_python
if defined PY goto python_ok

where winget >nul 2>&1
if errorlevel 1 goto no_winget
echo Python not found. Installing Python 3.12 via winget, please wait...
winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements
call :find_python
if defined PY goto python_ok
goto no_python

:python_ok
echo Python found: %PY%
echo.

echo [2/4] Installing Python packages: pywebview...
%PY% -m pip install --upgrade pip >nul 2>&1
%PY% -m pip install --upgrade pywebview
if errorlevel 1 goto pip_failed
echo.

echo [3/4] Checking Microsoft Edge WebView2 Runtime...
where winget >nul 2>&1
if errorlevel 1 goto skip_webview
winget install -e --id Microsoft.EdgeWebView2Runtime --silent --accept-package-agreements --accept-source-agreements
:skip_webview
echo.

echo [4/4] Optional: Sandboxie-Plus
echo It is needed only for the Steam launcher to run several accounts at once.
choice /c YN /m "Install Sandboxie-Plus now"
if errorlevel 2 goto skip_sandboxie
where winget >nul 2>&1
if errorlevel 1 goto skip_sandboxie
winget install -e --id Sandboxie.Plus --silent --accept-package-agreements --accept-source-agreements
:skip_sandboxie
echo.

echo Verifying installation...
%PY% -c "import tkinter, webview"
if errorlevel 1 goto verify_failed

echo.
echo Done
echo.
pause
exit /b 0

:no_winget
echo.
echo FAILED: Python is not installed and winget is not available.
echo Install Python 3.12 from https://www.python.org/downloads/ and tick "Add python.exe to PATH", then run this file again.
pause
exit /b 1

:no_python
echo.
echo FAILED: Python was installed but could not be found yet.
echo Close this window and run this file once more.
pause
exit /b 1

:pip_failed
echo.
echo FAILED: could not install pywebview. Check your internet connection and run this file again.
pause
exit /b 1

:verify_failed
echo.
echo FAILED: tkinter or pywebview is not working. Reinstall Python from python.org with the "tcl/tk" option enabled.
pause
exit /b 1

:find_python
set "PY="
for %%C in ("py -3" "python") do (
    if not defined PY (
        %%~C --version >nul 2>&1 && set "PY=%%~C"
    )
)
if not defined PY if exist "%LocalAppData%\Programs\Python\Python312\python.exe" set PY="%LocalAppData%\Programs\Python\Python312\python.exe"
exit /b 0