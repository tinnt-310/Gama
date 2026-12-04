@echo off
setlocal
set "ROOT=%~dp0"
if exist "%ROOT%.venv\Scripts\python.exe" (
    "%ROOT%.venv\Scripts\python.exe" "%ROOT%scripts\gama_gui.py" %*
) else (
    python "%ROOT%scripts\gama_gui.py" %*
)
exit /b %ERRORLEVEL%
