@echo off
title The 8th Alley - Teacher Server
cd /d "%~dp0"
echo ===================================================
echo   [The 8th Alley] Teacher Host Server
echo ===================================================
start "" "http://localhost:8080/teacher/"
node teacher\server.js
if %errorlevel% neq 0 (
  echo.
  echo [ERROR] Node.js server exited with an error.
  pause
)