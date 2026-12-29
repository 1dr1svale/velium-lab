@echo off
rem Lance opencode dans le lab avec toute la toolchain sur le PATH.
rem   lab.cmd          opencode seul
rem   lab.cmd --dbg    ouvre aussi x64dbg et x32dbg (leurs serveurs MCP demarrent avec eux)
call "%~dp0env.cmd"
cd /d "%LAB_HOME%"
set "XD=%LAB_HOME%\Tools\x64dbg\release"
if /i "%~1"=="--dbg" (
  start "" "%XD%\x64\x64dbg.exe"
  start "" "%XD%\x32\x32dbg.exe"
  shift
)
rem Jetons MCP relus a chaque lancement dans la config du plugin (suit une regeneration du jeton).
set "TOKF=%TEMP%\lab_dbg_tokens_%RANDOM%.cmd"
"%LAB_HOME%\Tools\venvs\re\Scripts\python.exe" "%LAB_HOME%\Setup\scripts\dbg_tokens.py" cmd > "%TOKF%"
call "%TOKF%"
del "%TOKF%" >nul 2>&1
set "TOKF="
opencode %1 %2 %3 %4 %5 %6 %7 %8 %9
