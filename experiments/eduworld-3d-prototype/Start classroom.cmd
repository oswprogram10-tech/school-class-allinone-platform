@echo off
setlocal
cd /d "%~dp0"
set "EDUWORLD_NODE=node"
where node >nul 2>nul
if errorlevel 1 (
  if exist "%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin\node.exe" (
    set "EDUWORLD_NODE=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin\node.exe"
  ) else (
    echo Node.js 22.5 or later is required. No package install is needed.
    pause
    exit /b 1
  )
)
"%EDUWORLD_NODE%" -e "const v=process.versions.node.split('.').map(Number);if(v[0]<22||(v[0]===22&&v[1]<5))process.exit(1)"
if errorlevel 1 (
  echo Node.js 22.5 or later is required.
  pause
  exit /b 1
)
"%EDUWORLD_NODE%" server.cjs
pause
