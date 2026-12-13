@echo off
REM Bir tıklama — Google Play AAB (market formatı)
setlocal EnableExtensions
cd /d "%~dp0"
title bilgi — Play Market AAB

echo.
echo   bilgi — Google Play AAB
echo   ======================
echo   API: https://bilik.sayt.cam
echo   Paket: az.imtahansistemi.student_app
echo   Cixis: aab_output\bilgi-latest.aab
echo.

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\build-android-aab-prod.ps1"
set "EC=%ERRORLEVEL%"

if "%EC%"=="0" (
  echo.
  echo   Play Console-a yukle: aab_output\bilgi-latest.aab
  if exist "%~dp0aab_output" start "" explorer "%~dp0aab_output"
) else (
  echo.
  echo   Xeta. Keystore yoxdursa once bilgi-Play-Keystore.bat isledin.
)

echo.
pause
endlocal & exit /b %EC%
