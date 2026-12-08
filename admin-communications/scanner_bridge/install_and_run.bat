@echo off
chcp 65001 >nul
setlocal
set "HERE=%~dp0"
pushd "%HERE%" 2>nul
title Scanner Bridge - خدمة المسح المحلية

rem تشغيل خدمة المسح المحلي على جهاز المستخدم: يثبت المتطلبات مرة واحدة ثم يشغّل الخدمة.
rem كل المسارات مبنية على %~dp0 (مجلد هذا الملف) لا على مجلد التشغيل الحالي، لأن النقر
rem المزدوج من Explorer والتشغيل كمسؤول يغيّران مجلد التشغيل، ومجلد الشبكة \\server\share
rem لا يقبله cd /d. فلا يعتمد التثبيت ولا التشغيل على مكان التشغيل.

echo.
echo خدمة المسح المحلي - تثبيت وتشغيل مرة واحدة
echo المجلد: %HERE%
echo.

rem ---- الملفات المطلوبة بجانب هذا الملف ----
set "MISSING="
if not exist "%HERE%scanner_bridge.py" set "MISSING=%MISSING% scanner_bridge.py"
if not exist "%HERE%requirements-scanner.txt" set "MISSING=%MISSING% requirements-scanner.txt"
if not "%MISSING%"=="" goto :missing

rem ---- بايثون ----
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY goto :nopython

echo [1/2] تثبيت المتطلبات (pywin32 وPillow وrequests) لأول مرة...
%PY% -m pip install --user --disable-pip-version-check --no-input -r "%HERE%requirements-scanner.txt"
if errorlevel 1 goto :pipfail

echo [2/2] تشغيل خدمة المسح على http://127.0.0.1:8767
echo اترك هذه النافذة مفتوحة أثناء العمل. للإيقاف اضغط Ctrl+C.
echo.
%PY% "%HERE%scanner_bridge.py" %*
echo.
echo توقفت خدمة المسح.
pause
exit /b 0

:missing
echo [خطأ] ملفات الحزمة غير موجودة بجانب هذا الملف:
echo   %MISSING%
echo.
echo المجلد الذي شُغّل منه هذا الملف: %HERE%
echo.
echo فك ضغط الحزمة كاملة (Extract All) في مجلد على القرص، ثم شغّل
echo install_and_run.bat من داخل المجلد المفكوك، لا من نافذة الملف المضغوط.
pause
exit /b 2

:nopython
echo [خطأ] Python غير مثبت على هذا الجهاز.
echo نزّل Python 3.9 أو أحدث من: https://www.python.org/downloads/windows/
echo أثناء التثبيت علّم على "Add python.exe to PATH"، ثم شغّل هذا الملف مرة أخرى.
start "" https://www.python.org/downloads/windows/
pause
exit /b 1

:pipfail
echo [خطأ] تعذر تثبيت المتطلبات. تأكد من الاتصال بالإنترنت ثم أعد المحاولة.
echo أو نفّذ يدوياً من موجّه الأوامر:
echo    %PY% -m pip install --user -r "%HERE%requirements-scanner.txt"
pause
exit /b 1
