@echo off
cd /d "%~dp0"
python -B CAP_Unified/server.py --open
if errorlevel 1 pause
