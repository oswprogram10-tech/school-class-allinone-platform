@echo off
setlocal
chcp 65001 >nul
title Classroom Platform
cd /d "%~dp0"

where python >nul 2>&1
if errorlevel 1 goto try_py
python --version >nul 2>&1
if errorlevel 1 goto try_py
python "%~dp0launch.py" %*
set "START_EXIT_CODE=%ERRORLEVEL%"
goto finish

:try_py
where py >nul 2>&1
if errorlevel 1 goto missing_python
py -3 --version >nul 2>&1
if errorlevel 1 goto missing_python
py -3 "%~dp0launch.py" %*
set "START_EXIT_CODE=%ERRORLEVEL%"
goto finish

:missing_python
echo Python 3.9 or newer was not found. Install Python and enable Add Python to PATH.
set "START_EXIT_CODE=1"

:finish
if not "%START_EXIT_CODE%"=="0" echo Startup failed. See the error message above.
if not defined CLASSROOM_NO_PAUSE pause
exit /b %START_EXIT_CODE%
