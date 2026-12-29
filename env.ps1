# Environnement du lab RE — à dot-sourcer :  . .\env.ps1
$env:LAB_HOME = $PSScriptRoot
$T = Join-Path $PSScriptRoot 'Tools'
$env:JAVA_HOME = "$T\jdk"
$env:GHIDRA_INSTALL_DIR = "$T\ghidra"
$env:SLEIGHHOME = "$T\radare2\share\r2ghidra_sleigh"
$env:DOTNET_ROOT = "$T\dotnet"; $env:DOTNET_CLI_TELEMETRY_OPTOUT = '1'; $env:DOTNET_NOLOGO = '1'
$env:VIRTUAL_ENV = "$T\venvs\re"
$env:UV_PYTHON_INSTALL_DIR = "$T\python"; $env:UV_CACHE_DIR = "$PSScriptRoot\.dl\uv-cache"; $env:UV_PYTHON_PREFERENCE = 'only-managed'
$env:PYTHONUTF8 = '1'
$dirs = @("$PSScriptRoot\Setup\bin","$T\venvs\re\Scripts","$T\jdk\bin","$T\ghidra\support","$T\radare2\bin","$T\jadx\bin","$T\die","$T\capa","$T\floss","$T\yara-x","$T\llvm-mingw\bin","$T\cmake\bin","$T\ninja","$T\nasm","$T\upx","$T\objdiff","$T\dotnet","$T\dotnet-tools","$T\uv")
$env:PATH = ($dirs -join ';') + ';' + $env:PATH
# Jetons MCP de x64dbg / x32dbg (relus dans la config du plugin)
& "$T\venvs\re\Scripts\python.exe" "$PSScriptRoot\Setup\scripts\dbg_tokens.py" sh | ForEach-Object { if ($_ -match "^export (\w+)='(.*)'$") { Set-Item "env:$($Matches[1])" $Matches[2] } }
