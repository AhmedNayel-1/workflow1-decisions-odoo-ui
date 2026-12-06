@echo off
REM تشغيل خدمة المسح المحلية. اترك النافذة مفتوحة أثناء العمل.
cd /d "%~dp0"
python scanner_bridge.py %*
pause
