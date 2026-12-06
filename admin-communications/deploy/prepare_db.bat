@echo off
chcp 65001 >nul
cd /d "%~dp0app\admin-communications"
set PYTHONUTF8=1
..\..\venv\Scripts\python.exe manage.py migrate
if errorlevel 1 echo فشل إنشاء الجداول. راجع بيانات قاعدة البيانات في ملف .env
pause
