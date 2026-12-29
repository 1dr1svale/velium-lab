<#
  Guest provisioning (runs once as SYSTEM through SetupComplete.cmd).
  Goal: a kernel test machine that an agent can drive without a human:
  test signing, KDNET, kernel dumps + NMI dumps, DbgPrint visible, VBS/HVCI and the driver
  blocklist off, no Windows Update / sleep, WinRM, autologon. Each step is best effort and logged.
#>
$ErrorActionPreference = 'Continue'
Start-Transcript -Path C:\Lab\provision.log -Append | Out-Null
$g = Get-Content C:\Lab\guest.json -Raw | ConvertFrom-Json
function Step($name, [scriptblock]$sb) {
    try { & $sb; Write-Output "[OK]   $name" } catch { Write-Output "[FAIL] $name : $_" }
}
function RegSet($path, $name, $value, $type = 'DWord') {
    if (-not (Test-Path $path)) { New-Item -Path $path -Force | Out-Null }
    New-ItemProperty -Path $path -Name $name -Value $value -PropertyType $type -Force | Out-Null
}

# ---------- Network: fixed IP on the lab switch ----------
Step 'execution-policy (lab tooling runs temp .ps1 in the guest)' {
    Set-ExecutionPolicy RemoteSigned -Scope LocalMachine -Force
}
Step 'network' {
    $nic = $null
    for ($i = 0; $i -lt 60 -and -not $nic; $i++) {
        $nic = Get-NetAdapter -Physical -ErrorAction SilentlyContinue | Where-Object Status -eq 'Up' | Select-Object -First 1
        if (-not $nic) { Start-Sleep 2 }
    }
    if (-not $nic) { throw 'no network adapter up' }
    Set-NetIPInterface -InterfaceIndex $nic.ifIndex -Dhcp Disabled
    Get-NetIPAddress -InterfaceIndex $nic.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue | Remove-NetIPAddress -Confirm:$false
    Get-NetRoute -InterfaceIndex $nic.ifIndex -DestinationPrefix 0.0.0.0/0 -ErrorAction SilentlyContinue | Remove-NetRoute -Confirm:$false
    $p = @{ InterfaceIndex = $nic.ifIndex; IPAddress = $g.guestIp; PrefixLength = $g.prefixLength }
    if ($g.guestInternet) { $p.DefaultGateway = $g.hostIp }
    New-NetIPAddress @p | Out-Null
    Set-DnsClientServerAddress -InterfaceIndex $nic.ifIndex -ServerAddresses $g.dns
    Set-NetConnectionProfile -InterfaceIndex $nic.ifIndex -NetworkCategory Private -ErrorAction SilentlyContinue
}
Step 'firewall off (isolated lab)' { Set-NetFirewallProfile -Profile Domain,Private,Public -Enabled False }
Step 'winrm' {
    Enable-PSRemoting -Force -SkipNetworkProfileCheck | Out-Null
    RegSet 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System' LocalAccountTokenFilterPolicy 1
}

# ---------- Boot: test signing + kernel debugger ----------
Step 'testsigning' { bcdedit /set '{current}' testsigning on | Out-Null; if ($LASTEXITCODE) { throw "bcdedit $LASTEXITCODE" } }
Step 'nointegritychecks' { bcdedit /set '{current}' nointegritychecks on | Out-Null }
Step 'boot: timeout 0, no recovery loop' {
    bcdedit /timeout 0 | Out-Null
    bcdedit /set '{current}' bootstatuspolicy IgnoreAllFailures | Out-Null
    bcdedit /set '{current}' recoveryenabled No | Out-Null
}
if ($g.kdnetEnabled) {
    Step 'kdnet' {
        bcdedit /dbgsettings net "hostip:$($g.hostIp)" "port:$($g.kdnetPort)" "key:$($g.kdnetKey)" | Out-Null
        if ($LASTEXITCODE) { throw "dbgsettings $LASTEXITCODE" }
        bcdedit /debug '{current}' on | Out-Null
    }
}

# ---------- Crash dumps ----------
Step 'crash dumps' {
    $cc = 'HKLM:\SYSTEM\CurrentControlSet\Control\CrashControl'
    RegSet $cc CrashDumpEnabled 2          # kernel memory dump
    RegSet $cc AutoReboot 1
    RegSet $cc Overwrite 1
    RegSet $cc AlwaysKeepMemoryDump 1      # keep the dump even when disk space is low
    RegSet $cc LogEvent 1
    RegSet $cc NMICrashDump 1              # Debug-VM -InjectNonMaskableInterrupt => BSOD + dump (hangs)
    RegSet $cc DisplayParameters 1
    RegSet $cc DumpFile '%SystemRoot%\MEMORY.DMP' 'ExpandString'
    RegSet $cc MinidumpDir '%SystemRoot%\Minidump' 'ExpandString'
}
Step 'DbgPrint visible (Debug Print Filter)' {
    RegSet 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Debug Print Filter' DEFAULT 0xFFFFFFFF
}

# ---------- Code integrity: VBS / HVCI / blocklist ----------
Step 'VBS/HVCI off' {
    RegSet 'HKLM:\SYSTEM\CurrentControlSet\Control\DeviceGuard' EnableVirtualizationBasedSecurity 0
    RegSet 'HKLM:\SYSTEM\CurrentControlSet\Control\DeviceGuard\Scenarios\HypervisorEnforcedCodeIntegrity' Enabled 0
    RegSet 'HKLM:\SYSTEM\CurrentControlSet\Control\Lsa' LsaCfgFlags 0
}
Step 'vulnerable driver blocklist off' { RegSet 'HKLM:\SYSTEM\CurrentControlSet\Control\CI\Config' VulnerableDriverBlocklistEnable 0 }
Step 'SmartScreen off' { RegSet 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\System' EnableSmartScreen 0 }

# ---------- Defender (best effort: Tamper Protection can refuse) ----------
Step 'defender exclusions' {
    Add-MpPreference -ExclusionPath 'C:\Tests', 'C:\Lab'
    Set-MpPreference -DisableRealtimeMonitoring $true -SubmitSamplesConsent 2 -MAPSReporting 0
    RegSet 'HKLM:\SOFTWARE\Policies\Microsoft\Windows Defender' DisableAntiSpyware 1
    RegSet 'HKLM:\SOFTWARE\Policies\Microsoft\Windows Defender\Real-Time Protection' DisableRealtimeMonitoring 1
}

# ---------- Stability / noise: no updates, sleep or background jobs ----------
Step 'windows update off' {
    RegSet 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU' NoAutoUpdate 1
    RegSet 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate' ExcludeWUDriversInQualityUpdate 1
    RegSet 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\DriverSearching' SearchOrderConfig 0
    foreach ($s in 'wuauserv', 'UsoSvc', 'DoSvc') { Stop-Service $s -Force -ErrorAction SilentlyContinue; Set-Service $s -StartupType Disabled -ErrorAction SilentlyContinue }
}
Step 'power: never sleep, hibernate off' {
    powercfg /change standby-timeout-ac 0; powercfg /change monitor-timeout-ac 0; powercfg /hibernate off
}
Step 'background noise off' {
    foreach ($s in 'SysMain', 'WSearch', 'DiagTrack') { Stop-Service $s -Force -ErrorAction SilentlyContinue; Set-Service $s -StartupType Disabled -ErrorAction SilentlyContinue }
    RegSet 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\DataCollection' AllowTelemetry 0
    Disable-ScheduledTask -TaskPath '\Microsoft\Windows\Defrag\' -TaskName 'ScheduledDefrag' -ErrorAction SilentlyContinue | Out-Null
}
Step 'UAC off (lab)' { RegSet 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System' EnableLUA 0 }
Step 'WER: no blocking UI, user-mode dumps' {
    RegSet 'HKLM:\SOFTWARE\Microsoft\Windows\Windows Error Reporting' DontShowUI 1
    RegSet 'HKLM:\SOFTWARE\Microsoft\Windows\Windows Error Reporting\LocalDumps' DumpType 2
    RegSet 'HKLM:\SOFTWARE\Microsoft\Windows\Windows Error Reporting\LocalDumps' DumpFolder 'C:\Tests\userdumps' 'ExpandString'
}
Step 'password never expires' { Set-LocalUser -Name $g.user -PasswordNeverExpires $true }

# ---------- Folders + boot hook ----------
Step 'folders' { foreach ($d in 'C:\Tests', 'C:\Tests\drivers', 'C:\Tests\userdumps', 'C:\Lab\tools') { New-Item -ItemType Directory -Force -Path $d | Out-Null } }
Step 'boot task' {
    $a = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument '-NoProfile -ExecutionPolicy Bypass -File C:\Lab\on-boot.ps1'
    $t = New-ScheduledTaskTrigger -AtStartup
    Register-ScheduledTask -TaskName 'KLabBoot' -Action $a -Trigger $t -User 'SYSTEM' -RunLevel Highest -Force | Out-Null
}

Set-Content C:\Lab\provisioned.flag (Get-Date -Format o)
Stop-Transcript | Out-Null
# Reboot to apply bcdedit / VBS / UAC. The KLabBoot task then writes boot.json (= VM ready).
shutdown.exe /r /t 10 /c "KLab provisioning done"
