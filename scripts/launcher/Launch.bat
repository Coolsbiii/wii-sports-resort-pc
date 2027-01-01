@echo off
rem Wii Sports Resort launcher - double-click this, then press Play.
rem Runs Launch.ps1 next to it: a home screen with one Play button.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Launch.ps1" %*
if errorlevel 1 pause
