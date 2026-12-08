@echo off
chcp 65001 >nul
setlocal
set "HERE=%~dp0"
pushd "%HERE%" 2>nul
title Scanner Bridge - خدمة المسح المحلية
rem تشغيل خدمة المسح المحلية بعد تثبيت المتطلبات. اترك النافذة مفتوحة أثناء العمل.
rem المسار مبني على %~dp0 حتى يعمل من أي مجلد تشغيل.

if not exist "%HERE%scanner_bridge.py" goto :missing

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY goto :nopython

%PY% "%HERE%scanner_bridge.py" %*
pause
exit /b 0

:missing
echo [خطأ] الملف scanner_bridge.py غير موجود بجانب هذا الملف.
echo المجلد: %HERE%
pause
exit /b 2

:nopython
echo [خطأ] Python غير مثبت على هذا الجهاز.
echo نزّله من: https://www.python.org/downloads/windows/
pause
exit /b 1
