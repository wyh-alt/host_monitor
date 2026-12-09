@echo off
setlocal
cd /d "%~dp0"
if not exist "data" mkdir data
python -m uvicorn app.main:app --host 0.0.0.0 --port 8848 --no-access-log
