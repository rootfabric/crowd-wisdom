@echo off
setlocal
cd /d %~dp0\..
if not exist .env (
  echo No .env found. Copy .env.example to .env first.
  exit /b 1
)
set OPENCODE_SERVER_MODE=web
python scripts\start_opencode_server.py
