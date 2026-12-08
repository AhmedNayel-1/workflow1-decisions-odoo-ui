@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title Scanner Bridge - خدمة المسح المحلية

rem تشغيل خدمة المسح المحلي على جهاز المستخدم.
rem يحتاج Python 3.9 أو أحدث مثبتاً من python.org مع تعليم "Add python.exe to PATH".
rem يعمل بالضغط المزدوج: يثبت المتطلبات مرة واحدة ثم يشغّل الخدمة على 127.0.0.1:8767.

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY goto :nopython

echo [1/2] تثبيت متطلبات المسح (pywin32 وPillow وrequests) لأول مرة...
%PY% -m pip install --user --disable-pip-version-check --no-input -r requirements-scanner.txt
if errorlevel 1 goto :pipfail

echo [2/2] تشغيل خدمة المسح على http://127.0.0.1:8767
echo اترك هذه النافذة مفتوحة أثناء العمل. للإيقاف اضغط Ctrl+C.
echo.
%PY% scanner_bridge.py %*
echo.
echo توقفت خدمة المسح.
pause
exit /b 0

:nopython
echo Python غير مثبت على هذا الجهاز.
echo نزّل Python 3.9 أو أحدث من: https://www.python.org/downloads/windows/
echo أثناء التثبيت علّم على "Add python.exe to PATH"، ثم شغّل هذا الملف مرة أخرى.
start "" https://www.python.org/downloads/windows/
pause
exit /b 1

:pipfail
echo تعذر تثبيت المتطلبات. تأكد من الاتصال بالإنترنت ثم أعد المحاولة.
echo أو نفّذ يدوياً من موجّه الأوامر داخل هذا المجلد:
echo    %PY% -m pip install -r requirements-scanner.txt
pause
exit /b 1
