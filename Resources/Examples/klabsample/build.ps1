<#
  Builds klabsample.sys (WDK + MSVC, no .vcxproj) then test-signs it.
  Output: tests\examples\klabsample\build\klabsample.sys + .pdb
#>
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
$Root = (Resolve-Path (Join-Path $here '..\..\..')).Path
$out = Join-Path $here 'build'; New-Item -ItemType Directory -Force $out | Out-Null

$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
$vs = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (-not $vs) { throw 'Visual Studio with the C++ tools (VC.Tools.x86.x64) not found' }
$vcvars = Join-Path $vs 'VC\Auxiliary\Build\vcvars64.bat'

$kits = "${env:ProgramFiles(x86)}\Windows Kits\10"
$ver = (Get-ChildItem "$kits\Include" -Directory | Where-Object { Test-Path "$($_.FullName)\km\ntddk.h" } | Sort-Object Name -Descending | Select-Object -First 1).Name
if (-not $ver) { throw 'WDK not found (Include\<ver>\km\ntddk.h)' }
$inc = "/I`"$kits\Include\$ver\km`" /I`"$kits\Include\$ver\shared`" /I`"$kits\Include\$ver\km\crt`""
$lib = "$kits\Lib\$ver\km\x64"

$cl = "cl /nologo /kernel /c /W4 /WX /Zi /O2 /GS- /Gy /Zp8 /D_AMD64_ /DAMD64 /D_WIN64 /DWINNT=1 /DNTDDI_VERSION=0x0A000000 $inc /Fd`"$out\klabsample_c.pdb`" /Fo`"$out\klabsample.obj`" `"$here\klabsample.c`""
$link = "link /nologo /DRIVER /SUBSYSTEM:NATIVE /ENTRY:DriverEntry /NODEFAULTLIB /DEBUG /INCREMENTAL:NO /OPT:REF /RELEASE /MACHINE:X64 /OUT:`"$out\klabsample.sys`" /PDB:`"$out\klabsample.pdb`" `"$out\klabsample.obj`" `"$lib\ntoskrnl.lib`" `"$lib\hal.lib`""
$bat = Join-Path $out 'build.cmd'
"@set `"PATH=%PATH%;${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer`"`r`n@call `"$vcvars`" >nul`r`n$cl || exit /b 1`r`n$link || exit /b 1`r`n" | Set-Content $bat -Encoding ASCII
cmd /c "`"$bat`""
if ($LASTEXITCODE) { throw "build failed ($LASTEXITCODE)" }
& (Join-Path $Root 'scripts\sign-driver.ps1') (Join-Path $out 'klabsample.sys')
