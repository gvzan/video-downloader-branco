@echo off
setlocal
@if not exist "%~dp0.venv\Scripts\python.exe" exit /b 1
"%~dp0.venv\Scripts\python.exe" -u "%~dp0native_host.py"
