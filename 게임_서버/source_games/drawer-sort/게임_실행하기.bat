@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 단어와 사물의 서랍장 (The Drawer of Words & Things)

echo ======================================================================
echo   [단어와 사물의 서랍장] 게임 서버 및 브라우저를 실행합니다...
echo ======================================================================
echo.

:: 1. node_modules 설치 여부 확인
if not exist "node_modules" (
    echo [안내] 처음 실행을 위해 필요한 패키지를 설치합니다.
    echo        잠시만 기다려주세요...
    call npm.cmd install
    if errorlevel 1 (
        echo [오류] 패키지 설치 중 문제가 발생했습니다. Node.js 설치를 확인해주세요.
        pause
        exit /b 1
    )
    echo [완료] 패키지 설치 완료!
    echo.
)

:: 2. 2초 후 브라우저 자동 접속 예약
start /b cmd /c "timeout /t 2 /nobreak >nul & start http://localhost:3000"

echo [안내] 로컬 서버를 구동하고 웹 브라우저를 엽니다.
echo [안내] 주소: http://localhost:3000
echo.
echo * 게임을 종료하려면 이 검은색 콘솔 창을 닫아주세요.
echo ======================================================================
echo.

:: 3. Vite 개발 서버 실행
call npm.cmd run dev

pause
