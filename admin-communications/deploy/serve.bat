@echo off
chcp 65001 >nul
cd /d "%~dp0app\admin-communications"
set PYTHONUTF8=1
if not exist "..\..\venv\Scripts\python.exe" ( echo [خطأ] لا توجد بيئة venv. شغل install.bat أولا. & pause & exit /b 1 )
if not exist ".env" ( echo [خطأ] لا يوجد ملف .env في هذا المجلد. & pause & exit /b 1 )
echo التشغيل على المنفذ 8000 - لتغيير المنفذ عدل الرقم 8000 في هذا الملف
..\..\venv\Scripts\python.exe -m waitress --listen=0.0.0.0:8000 --threads=8 config.wsgi:application
echo.
echo توقف الخادم.
pause
