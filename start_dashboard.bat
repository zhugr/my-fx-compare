@echo off
cd /d "%~dp0"
python -m local_dashboard.server
pause
