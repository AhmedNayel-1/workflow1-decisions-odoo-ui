@echo off
chcp 65001 >nul
cd /d "%~dp0app\admin-communications"
set PYTHONUTF8=1
..\..\venv\Scripts\python.exe manage.py migrate
if errorlevel 1 (
  echo فشل إنشاء الجداول. راجع بيانات قاعدة البيانات في ملف .env
  pause
  exit /b 1
)
echo.
echo إنشاء حساب المدير الأعلى ^(an^)...
echo سيُطلب منك الآن كتابة كلمة مرور. لن تظهر الحروف على الشاشة.
echo الشرط: 12 حرفاً على الأقل، ولا تُقبل كلمة المرور 123.
..\..\venv\Scripts\python.exe scripts\install_helper.py ensure-superuser .
if errorlevel 1 (
  echo لم يُنشأ حساب المدير الأعلى. أعد تشغيل prepare_db.bat لإدخال كلمة مرور مقبولة.
  pause
  exit /b 1
)
pause
