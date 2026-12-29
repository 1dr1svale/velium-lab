@echo off
rem UnknownCheats (uc-mcp) :  lab-uc login ^| login-persistent ^| import-cookies ^| test
call "%~dp0..\..\env.cmd"
set "UC=%LAB_HOME%\Integrations\uc-mcp"
set "PY=%LAB_HOME%\Tools\venvs\mcp-uc\Scripts\python.exe"
set "UC_DATA_DIR=%UC%\data"
set "PYTHONIOENCODING=utf-8"
pushd "%UC%"
if /i "%~1"=="login" ( "%PY%" login.py %2 %3 %4 & goto :end )
if /i "%~1"=="login-persistent" ( "%PY%" login_persistent.py %2 %3 %4 & goto :end )
if /i "%~1"=="import-cookies" ( "%PY%" import_cookies.py %2 %3 %4 & goto :end )
if /i "%~1"=="test" ( "%PY%" -m pytest tests -q %2 %3 %4 & goto :end )
echo usage : lab-uc login ^| login-persistent ^| import-cookies ^| test
popd & exit /b 2
:end
set "RC=%ERRORLEVEL%"
popd
exit /b %RC%
