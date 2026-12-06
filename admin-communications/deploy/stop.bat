@echo off
chcp 65001 >nul
echo إيقاف الخادم...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$p = @(Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { $_.CommandLine -like '*waitress*' }); if ($p.Count -gt 0) { $p | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }; Write-Output ('تم إيقاف ' + $p.Count + ' عملية') } else { Write-Output 'لا يوجد خادم يعمل' }"
exit /b 0
