@echo off
cd /d "%~dp0"
title Edu-Runner 3D

echo ========================================================
echo   Edu-Runner 3D: OX Run ^& Solve
echo   Starting game server...
echo ========================================================
echo.

if not exist node_modules call npm.cmd install
if not exist prisma\dev.db call npx.cmd prisma migrate deploy
if not exist dist\index.html call npx.cmd vite build

echo.
echo * Student Page (Play):  http://localhost:3000
echo * Teacher Page (Admin): http://localhost:3000/teacher.html
echo.
echo Opening browser...
start http://localhost:3000

echo.
echo Game server is running. Press Ctrl+C to stop.
echo ========================================================
echo.

node server.js
if errorlevel 1 pause
