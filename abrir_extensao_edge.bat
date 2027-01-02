@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" setup_brave.py --open --edge
if errorlevel 1 pause
