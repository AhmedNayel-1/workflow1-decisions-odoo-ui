; خطافات المثبّت (NSIS) لرفيق المسح:
; - إيقاف أي نسخة عاملة قبل الترقية.
; - تسجيل التشغيل التلقائي للمستخدم الحالي فقط (HKCU) بلا مسؤول.
; - إزالة التشغيل التلقائي عند الإزالة.

!macro customInit
  nsExec::Exec 'taskkill /F /IM ScannerCompanion.exe /T'
!macroend

!macro customInstall
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "ScannerCompanion" '"$INSTDIR\ScannerCompanion.exe" --background'
!macroend

!macro customUnInstall
  DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "ScannerCompanion"
  nsExec::Exec 'taskkill /F /IM ScannerCompanion.exe /T'
!macroend
