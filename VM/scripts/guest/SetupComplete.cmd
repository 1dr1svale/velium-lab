@echo off
rem Runs as SYSTEM at the end of Windows setup (before the first logon).
powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:\Lab\provision.ps1 > C:\Lab\provision.stdout.log 2>&1
