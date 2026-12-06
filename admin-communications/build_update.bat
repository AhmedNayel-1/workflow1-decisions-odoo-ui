@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo ============================================
echo  إنشاء ملف تحديث من الفرع الحالي
echo ============================================
git rev-parse --git-dir >nul 2>&1
if errorlevel 1 ( echo [خطأ] هذا المجلد ليس مستودع git. & pause & exit /b 1 )
for /f %%i in ('git rev-parse --abbrev-ref HEAD') do set "BR=%%i"
for /f %%i in ('git rev-parse --short HEAD') do set "H=%%i"
echo الفرع الحالي: %BR%
echo الإصدار: %H%
git status --porcelain | findstr /r "." >nul
if not errorlevel 1 echo [تنبيه] توجد تعديلات غير محفوظة في الشجرة، ولن تدخل ملف التحديث. اعمل commit أولا لو أردت ضمها.
echo.
if exist "%~dp0_upd_tmp" rmdir /s /q "%~dp0_upd_tmp"
mkdir "%~dp0_upd_tmp\app"
git archive --format=zip --prefix=admin-communications/ -o "%~dp0_upd_tmp\app.zip" HEAD:admin-communications
if errorlevel 1 ( echo [خطأ] فشل git archive. & goto :err )
powershell -NoProfile -ExecutionPolicy Bypass -Command "Expand-Archive -LiteralPath '%~dp0_upd_tmp\app.zip' -DestinationPath '%~dp0_upd_tmp\app' -Force"
if errorlevel 1 ( echo [خطأ] فشل فك أرشيف التطبيق. & goto :err )
if exist "%~dp0deploy" (
  xcopy "%~dp0deploy\*" "%~dp0_upd_tmp\" /E /Y /Q >nul
  if errorlevel 1 ( echo [خطأ] فشل نسخ سكربتات التشغيل. & goto :err )
)
set "OUT=%~dp0..\update_%H%.zip"
if exist "%OUT%" del /q "%OUT%"
powershell -NoProfile -ExecutionPolicy Bypass -Command "Compress-Archive -Path '%~dp0_upd_tmp\*' -DestinationPath '%OUT%' -Force"
if errorlevel 1 ( echo [خطأ] فشل إنشاء ملف التحديث. & goto :err )
rmdir /s /q "%~dp0_upd_tmp"
echo.
echo تم إنشاء ملف التحديث:
echo   %OUT%
echo يحتوي على app\admin-communications\ من الفرع %BR% عند الإصدار %H%،
echo ومعها سكربتات التشغيل من مجلد deploy إن وُجد.
pause
exit /b 0
:err
echo.
echo لم يتم إنشاء ملف التحديث.
pause
exit /b 1
