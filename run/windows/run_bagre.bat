@echo off
cd /d "%~dp0..\.."
if exist "C:\ffmpeg\bin\ffmpeg.exe" set "PATH=%PATH%;C:\ffmpeg\bin"
set "PATH=%PATH%;%LOCALAPPDATA%\Microsoft\WinGet\Links"
"venv\Scripts\pythonw.exe" "bagre.py"
