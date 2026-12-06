@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "ZIP=%~1"
if "%ZIP%"=="" set "ZIP=update.zip"
set "APP=app\admin-communications"

echo ============================================
echo  تحديث المنظومة من ملف تحديث
echo ============================================
if not exist "%ZIP%" ( echo [خطأ] لم أجد ملف التحديث: %ZIP% & echo ضع الملف بجوار هذا السكربت أو اسحب الملف على update.bat & goto :end_fail )
if not exist "venv\Scripts\python.exe" ( echo [خطأ] لا توجد بيئة venv. شغل install.bat أولا. & goto :end_fail )
if not exist "%APP%\.env" ( echo [خطأ] لا يوجد ملف الإعدادات %APP%\.env & goto :end_fail )

echo [1/6] إيقاف الخادم...
call stop.bat
if errorlevel 1 ( echo [خطأ] تعذر إيقاف الخادم. لم يتغير أي شيء. & goto :end_fail )

echo [2/6] نسخة احتياطية من مجلد التطبيق...
set "BK=backup_%DATE:/=-%_%TIME::=-%"
set "BK=%BK: =_%"
mkdir "%BK%" 2>nul
robocopy "%APP%" "%BK%\admin-communications" /E /NFL /NDL /NJH /NJS /NP /XD media storage_vault >nul
if errorlevel 8 ( echo [خطأ] فشل النسخ الاحتياطي. لم يتغير أي شيء. & goto :end_fail )
echo      النسخة الاحتياطية: %BK%

echo [3/6] فك ملف التحديث...
if exist _upd rmdir /s /q _upd
mkdir _upd
powershell -NoProfile -ExecutionPolicy Bypass -Command "Expand-Archive -LiteralPath '%ZIP%' -DestinationPath '_upd' -Force"
if errorlevel 1 ( echo [خطأ] تعذر فك ضغط ملف التحديث. & goto :restore )
if not exist "_upd\%APP%\manage.py" ( echo [خطأ] ملف التحديث لا يحتوي %APP%\manage.py & goto :restore )

echo [4/6] استبدال ملفات التطبيق مع الإبقاء على media و storage_vault و .env ...
robocopy "_upd\%APP%" "%APP%" /MIR /NFL /NDL /NJH /NJS /NP /XD media storage_vault /XF .env >nul
if errorlevel 8 ( echo [خطأ] فشل نسخ ملفات التطبيق. & goto :restore )

echo [5/6] تحديث قاعدة البيانات...
pushd "%APP%"
..\..\venv\Scripts\python.exe manage.py migrate --noinput
set "MIG=%errorlevel%"
popd
if not "%MIG%"=="0" ( echo [خطأ] فشل تحديث قاعدة البيانات. راجع الرسالة أعلاه وبيانات الاتصال في .env & goto :restore )

echo [6/6] تشغيل الخادم...
start "AC Server" cmd /c serve.bat
timeout /t 6 >nul
powershell -NoProfile -Command "if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) { exit 0 } else { exit 1 }"
if errorlevel 1 ( echo [خطأ] لم يستجب الخادم على المنفذ 8000. & goto :restore )

echo.
echo تم التحديث بنجاح. النسخة السابقة محفوظة في %BK%
goto :end_ok

:restore
echo.
echo [إرجاع] إعادة ملفات النسخة السابقة...
robocopy "%BK%\admin-communications" "%APP%" /MIR /NFL /NDL /NJH /NJS /NP /XD media storage_vault /XF .env >nul
echo [إرجاع] إعادة تشغيل الخادم...
start "AC Server" cmd /c serve.bat
echo [إرجاع] تم إرجاع النسخة السابقة. النسخة الاحتياطية في %BK%
goto :end_fail

:end_fail
echo.
echo التحديث لم يكتمل.
pause
exit /b 1

:end_ok
pause
exit /b 0
