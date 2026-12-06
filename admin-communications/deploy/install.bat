@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo ============================================
echo  تثبيت منظومة الاتصالات الإدارية (بدون إنترنت)
echo ============================================
echo.
if not exist "wheelhouse" ( echo [خطأ] مجلد wheelhouse غير موجود بجوار هذا الملف. & echo فك ضغط wheelhouse-win64-py311.zip في نفس المجلد ثم أعد المحاولة. & goto :err )
echo [1/4] إنشاء البيئة الافتراضية ببايثون 3.11 ...
py -3.11 -m venv venv
if errorlevel 1 goto :err
echo.
echo [2/4] تثبيت الحزم من مجلد wheelhouse ...
venv\Scripts\python.exe -m pip install --no-index --find-links wheelhouse -r app\admin-communications\requirements.txt
if errorlevel 1 goto :err
venv\Scripts\python.exe -m pip install --no-index --find-links wheelhouse mssql-django pyodbc
if errorlevel 1 goto :err
echo.
echo [3/4] تجهيز الملفات الثابتة ...
pushd app\admin-communications
..\..\venv\Scripts\python.exe manage.py collectstatic --noinput
set "CS=%errorlevel%"
popd
if not "%CS%"=="0" goto :err
echo.
echo [4/4] تجهيز ملف الإعدادات ...
if exist "app\admin-communications\.env" (
  echo      ملف .env موجود بالفعل، لم ألمسه.
) else (
  copy /y ".env.example" "app\admin-communications\.env" >nul
  echo      أنشأت app\admin-communications\.env من النموذج. املأه ببيانات قاعدة البيانات.
)
echo.
echo تم التثبيت.
echo 1) عدل ملف app\admin-communications\.env ببيانات قاعدة البيانات والمفتاح السري.
echo 2) شغل prepare_db.bat مرة واحدة لإنشاء جداول قاعدة البيانات.
echo 3) شغل serve.bat للتشغيل، و stop.bat للإيقاف.
pause
exit /b 0
:err
echo.
echo فشل التثبيت. راجع الرسائل أعلاه.
pause
exit /b 1
