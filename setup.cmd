@echo off
rem Velium first-time setup, for people who are not using an AI agent.
rem Double-click this file, or run it from a terminal. It downloads the toolchain into Tools\.
setlocal
set "BASH="
if exist "%ProgramFiles%\Git\bin\bash.exe" set "BASH=%ProgramFiles%\Git\bin\bash.exe"
if not defined BASH if exist "%ProgramFiles(x86)%\Git\bin\bash.exe" set "BASH=%ProgramFiles(x86)%\Git\bin\bash.exe"
if not defined BASH if exist "%LocalAppData%\Programs\Git\bin\bash.exe" set "BASH=%LocalAppData%\Programs\Git\bin\bash.exe"
if not defined BASH (
  echo Git for Windows is required: it provides the bash shell the setup runs in.
  echo Install it with:   winget install --id Git.Git -e
  echo or from https://git-scm.com/download/win , then run setup.cmd again.
  pause
  exit /b 1
)
"%BASH%" "%~dp0Setup/setup.sh" %*
set "RC=%ERRORLEVEL%"
echo.
pause
exit /b %RC%
