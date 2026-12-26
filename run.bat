@echo off
cd /d "%~dp0"
py -m pip install -r requirements.txt || goto :error
start "" http://127.0.0.1:5000
py app.py
:error
pause
