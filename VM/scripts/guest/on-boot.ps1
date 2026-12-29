# Startup scheduled task (SYSTEM): writes C:\Lab\boot.json on every boot.
# The host reads it to detect a reboot (e.g. after a BSOD) and check the debug configuration.
$ErrorActionPreference = 'SilentlyContinue'
$os  = Get-CimInstance Win32_OperatingSystem
$bcd = (bcdedit /enum '{current}') -join "`n"
$dbg = (bcdedit /dbgsettings) -join "`n"
[ordered]@{
    bootTime     = $os.LastBootUpTime.ToString('o')
    build        = "$($os.Version) ($($os.Caption))"
    testsigning  = [bool]($bcd -match 'testsigning\s+Yes')
    debug        = [bool]($bcd -match '(?m)^debug\s+Yes')
    dbgsettings  = $dbg
    lastDumpTime = $(if (Test-Path C:\Windows\MEMORY.DMP) { (Get-Item C:\Windows\MEMORY.DMP).LastWriteTime.ToString('o') } else { $null })
} | ConvertTo-Json | Set-Content C:\Lab\boot.json -Encoding UTF8
