@echo off
chcp 65001 >nul
cd /d "%~dp0app\admin-communications"
set PYTHONUTF8=1
set DJANGO_DEBUG=True
..\..\venv\Scripts\python.exe manage.py runserver 8000
pause
