@echo off
rem KLab - full installation. Double-click it (elevates itself).
rem   1st run : enables Hyper-V -> REBOOT -> run again
rem   2nd run : vSwitch/NAT/firewall + VM built from the ISO in .\iso + "clean" checkpoint
setlocal
net session >nul 2>&1
if errorlevel 1 goto :elevate
cd /d "%~dp0"

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\host-setup.ps1"
if errorlevel 3 goto :reboot
if errorlevel 1 goto :fail

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\build-vm.ps1" %*
if errorlevel 1 goto :fail

echo.
echo === KLab ready. Sign out / back in once (Hyper-V Administrators group), then: lab.cmd doctor ===
pause
exit /b 0

:elevate
powershell.exe -NoProfile -Command "Start-Process -Verb RunAs -FilePath '%~f0'"
exit /b 0

:reboot
echo.
echo === Reboot the PC, then run setup.cmd again. ===
pause
exit /b 3

:fail
echo.
echo === FAILED - see the messages above. ===
pause
exit /b 1
