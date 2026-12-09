@echo off
chcp 65001 >nul
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$d=[Environment]::GetFolderPath('Desktop'); $s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d 'MineScope.lnk'));" ^
  "$s.TargetPath='%~dp0start.bat'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%~dp0minescope\web\img\minescope.ico';" ^
  "$s.Description='MineScope - аналітика Minecraft-YouTube'; $s.Save(); Write-Host ('Ярлик створено: ' + (Join-Path $d 'MineScope.lnk'))"
pause
