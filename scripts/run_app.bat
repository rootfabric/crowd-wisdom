@echo off
setlocal
cd /d %~dp0\..
if not exist .env (
  echo No .env found. Copy .env.example to .env first.
  exit /b 1
)
python -m uvicorn backend.app:app --host 0.0.0.0 --port 8088 --reload
