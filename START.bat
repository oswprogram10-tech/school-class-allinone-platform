@echo off
chcp 65001 >nul
title [Antigravity] AI 학급 진단 대시보드 및 멀티플레이어 학습 플랫폼
cd /d "%~dp0"

echo ====================================================================
echo   [Antigravity] AI 학급 진단 대시보드 및 멀티플레이어 학습 플랫폼 시작...
echo ====================================================================

if not exist "교사용_프로그램\pico\node_modules" (
    echo [의존성 확인] 피코 파크 웹소켓 라이브러리(ws)를 자동으로 설치합니다...
    cd /d "%~dp0교사용_프로그램\pico"
    call npm install --silent
    cd /d "%~dp0"
)

python "서버\start_server.py"
pause
