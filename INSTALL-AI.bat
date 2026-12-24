@echo off
cd /d "%~dp0"
py -3.11 -m venv .venv
if errorlevel 1 goto end
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install faster-whisper argostranslate edge-tts
:end
pause
