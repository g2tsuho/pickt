@echo off
chcp 65001 >nul
title PICKT 휴대폰 연결
cd /d "%~dp0"
set "PY="
for %%P in ("%USERPROFILE%\.anaconda\python.exe" "%USERPROFILE%\anaconda3\python.exe" "%USERPROFILE%\miniconda3\python.exe" "%LOCALAPPDATA%\Programs\Python\Python314\python.exe" "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" "%ProgramFiles%\Python314\python.exe" "%ProgramFiles%\Python313\python.exe" "%ProgramFiles%\Python312\python.exe" "C:\ProgramData\anaconda3\python.exe") do if not defined PY if exist %%P set "PY=%%~P"
if defined PY goto run
py -3 -c "" >nul 2>nul && set "PY=py"
if defined PY goto run
python -c "" >nul 2>nul && set "PY=python"
if defined PY goto run
echo.
echo   파이썬이 없어 켤 수 없음. python.org에서 설치한 뒤 다시 실행
echo.
pause
exit /b
:run
"%PY%" -I pickt_phone.py
echo.
echo   연결 끊김. 위에 오류가 보이면 화면을 찍어 보내기
pause
