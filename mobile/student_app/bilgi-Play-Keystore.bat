@echo off
REM Bir defe — Play upload JKS keystore yarat (offline backup et!)
setlocal EnableExtensions
cd /d "%~dp0"
title bilgi — Play Keystore (bir defe)

echo.
echo   bilgi — Play upload keystore
echo   ============================
echo   Package: az.imtahansistemi.student_app
echo   Fayl:    android\app\bilik-play-upload.jks
echo.
echo   DIQQET: Sifreleri ve JKS-i USB / password manager-da saxla.
echo   Play-e artiq yuklenibse KOHNE keystore-u saxla — yenisini yaratma.
echo.

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\create-play-upload-keystore.ps1"
echo.
pause
endlocal & exit /b %ERRORLEVEL%
