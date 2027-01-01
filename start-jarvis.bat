@echo off
cd /d "%~dp0"
set JARVIS_APP_DIR=%~dp0runtime
set JARVIS_HOST=0.0.0.0
python app\launch.py
