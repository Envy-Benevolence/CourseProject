@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
if not exist "app\main.py" goto fail
if not exist ".venv\Scripts\python.exe" goto fail
set "PROBE=%TEMP%\libra_start_%RANDOM%_%RANDOM%.txt"
".venv\Scripts\python.exe" -c "import fastapi,uvicorn,sqlalchemy,pydantic,jinja2,jwt,passlib,bcrypt,python_multipart,fitz; print('LIBRA_READY')" > "%PROBE%" 2>&1
findstr /x /c:"LIBRA_READY" "%PROBE%" >nul
if errorlevel 1 goto fail
if exist "%PROBE%" del "%PROBE%" >nul 2>&1
echo Open http://127.0.0.1:8000 after Uvicorn starts.
echo Press Ctrl+C to stop. No downloads or package installation on normal startup.
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
if errorlevel 1 goto server_fail
exit /b 0
:fail
if defined PROBE if exist "%PROBE%" (
    type "%PROBE%"
    del "%PROBE%" >nul 2>&1
)
echo ERROR: Run downloads\install_dependencies.bat or downloads\install_silero_all_in_one.bat first.
pause
exit /b 1
:server_fail
echo Server stopped with an error. See messages above.
pause
exit /b 1
