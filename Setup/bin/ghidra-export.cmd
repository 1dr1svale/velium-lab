@echo off
call "%~dp0..\..\env.cmd"
"%LAB_HOME%\Tools\venvs\re\Scripts\python.exe" "%LAB_HOME%\Setup\scripts\ghidra_export.py" %*
