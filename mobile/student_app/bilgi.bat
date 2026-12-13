@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title bilgi - Sagird App (Windows / Android)

:menu
cls
echo.
echo   bilgi - Sagird App
echo   ==================
echo   Qovluq: %CD%
echo   API canli: https://bilik.sayt.cam
echo.
echo   --- Windows ---
echo   1  Canli app ac                  bilik.sayt.cam
echo   2  Lokal app ac                  http://127.0.0.1:8000
echo   3  Windows release export        export\windows\
echo.
echo   --- Android APK ---
echo   4  Canli APK                     bilik.sayt.cam
echo   5  Lokal APK                     127.0.0.1:8000
echo   6  Telefona qurasdir + debug     canli
echo   7  Telefona qurasdir + debug     lokal
echo.
echo   --- Google Play AAB ---
echo   P  Play AAB hazirla               market yukleme formati
echo   K  Play keystore yarat            bir defe / JKS backup
echo.
echo   --- Komek ---
echo   8  flutter pub get
echo   9  flutter clean + pub get
echo   C  Chrome-da ac ^(canli^)
echo.
echo   0  Cixis
echo.
set "choice="
set /p choice=Secim: 

if /i "%choice%"=="1" goto run_prod
if /i "%choice%"=="2" goto run_local
if /i "%choice%"=="3" goto export_win
if /i "%choice%"=="4" goto apk_prod
if /i "%choice%"=="5" goto apk_local
if /i "%choice%"=="6" goto phone_prod
if /i "%choice%"=="7" goto phone_local
if /i "%choice%"=="P" goto aab_play
if /i "%choice%"=="p" goto aab_play
if /i "%choice%"=="K" goto play_keystore
if /i "%choice%"=="k" goto play_keystore
if /i "%choice%"=="8" goto pub_get
if /i "%choice%"=="9" goto clean
if /i "%choice%"=="C" goto run_chrome
if /i "%choice%"=="c" goto run_chrome
if "%choice%"=="0" goto exit_ok
if "%choice%"=="" goto menu

echo.
echo  Yanlis secim.
timeout /t 2 >nul
goto menu

:run_prod
echo.
echo  Canli Windows app basladilir...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\run-windows.ps1" -ApiBase "https://bilik.sayt.cam"
goto after_action

:run_local
echo.
echo  Lokal Windows app basladilir...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\run-windows.ps1" -ApiBase "http://127.0.0.1:8000"
goto after_action

:run_chrome
echo.
echo  Chrome ^(canli API^) basladilir...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\run-windows.ps1" -ApiBase "https://bilik.sayt.cam" -Device chrome
goto after_action

:export_win
echo.
echo  Windows release export hazirlanir...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\build-windows-export.ps1" -ApiBase "https://bilik.sayt.cam"
goto after_export

:apk_prod
echo.
echo  Canli Android APK hazirlanir...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\build-android-apk.ps1" -ApiBase "https://bilik.sayt.cam"
goto after_apk

:apk_local
echo.
echo  Lokal Android APK hazirlanir...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\build-android-apk.ps1" -ApiBase "http://127.0.0.1:8000"
goto after_apk

:phone_prod
echo.
echo  Telefon + canli API...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\run-android-phone.ps1" -ApiBase "https://bilik.sayt.cam"
goto after_action

:phone_local
echo.
echo  Telefon + lokal API...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\run-android-phone.ps1" -ApiBase "http://127.0.0.1:8000"
goto after_action

:pub_get
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\flutter-pub-get.ps1"
goto after_action

:clean
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\flutter-clean.ps1"
goto after_action

:aab_play
echo.
echo  Google Play AAB hazirlanir...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\build-android-aab-prod.ps1"
goto after_aab

:play_keystore
echo.
echo  Play upload keystore yaradilir (bir defe)...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\create-play-upload-keystore.ps1"
goto after_action

:after_aab
if errorlevel 1 (
  echo.
  echo  Emeliyyat xeta ile bitdi.
  echo  Keystore yoxdursa: K secimi ve ya bilgi-Play-Keystore.bat
) else (
  echo.
  echo  AAB: %~dp0aab_output\bilgi-latest.aab
  echo  Play Console-a el ile yukleyin.
  if exist "%~dp0aab_output" start "" explorer "%~dp0aab_output"
)
echo.
pause
goto menu

:after_apk
if errorlevel 1 (
  echo.
  echo  Emeliyyat xeta ile bitdi.
) else (
  echo.
  echo  APK: %~dp0apk_output
  if exist "%~dp0apk_output" start "" explorer "%~dp0apk_output"
)
echo.
pause
goto menu

:after_export
if errorlevel 1 (
  echo.
  echo  Emeliyyat xeta ile bitdi.
) else (
  echo.
  echo  Export: %~dp0export\windows
  if exist "%~dp0export\windows" start "" explorer "%~dp0export\windows"
)
echo.
pause
goto menu

:after_action
if errorlevel 1 (
  echo.
  echo  Emeliyyat xeta ile bitdi.
)
echo.
pause
goto menu

:exit_ok
endlocal
exit /b 0
