@echo off
chcp 65001 > nul
title 스마트 도넛 카운티 - 교실 서버
cls
echo ======================================================
echo    🍩 스마트 도넛 카운티 - 교실 멀티플레이어 서버
echo ======================================================
echo.
echo 서버를 시작합니다... 브라우저에서 교사용 화면을 엽니다.
echo.

start http://localhost:3000/teacher.html
node server.js

pause
