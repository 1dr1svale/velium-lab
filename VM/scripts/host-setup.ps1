#Requires -RunAsAdministrator
<#
  Phase 1 (host, admin): Hyper-V, user permissions, isolated vSwitch + NAT, firewall for KDNET.
  Idempotent: safe to run several times. Returns exit code 3 if a reboot is required.
#>
$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot -Parent
$cfg  = Get-Content (Join-Path $Root 'lab.config.json') -Raw | ConvertFrom-Json
$net  = $cfg.network
function Step($m) { Write-Host "[host-setup] $m" -ForegroundColor Cyan }

# 1. Hyper-V
$feat = Get-WindowsOptionalFeature -Online -FeatureName Microsoft-Hyper-V-All
if ($feat.State -ne 'Enabled') {
    Step 'Enabling Hyper-V (a reboot is required afterwards)...'
    Enable-WindowsOptionalFeature -Online -FeatureName Microsoft-Hyper-V-All -All -NoRestart | Out-Null
    Write-Host "`n>>> Hyper-V enabled. REBOOT the PC, then run setup.cmd again. <<<`n" -ForegroundColor Yellow
    exit 3
}
Step 'Hyper-V: enabled'
if (-not (Get-Command Get-VM -ErrorAction SilentlyContinue)) {
    Write-Host 'Hyper-V cmdlets missing: reboot to finish installation, then run setup.cmd again.' -ForegroundColor Yellow
    exit 3
}

# 2. Current user -> "Hyper-V Administrators" (SID S-1-5-32-578), so the agent runs without elevation
$grp  = (New-Object Security.Principal.SecurityIdentifier 'S-1-5-32-578').Translate([Security.Principal.NTAccount]).Value.Split('\')[-1]
$me   = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$members = @(Get-LocalGroupMember -Group $grp -ErrorAction SilentlyContinue | ForEach-Object { $_.Name })
if ($members -notcontains $me) {
    Step "Adding $me to '$grp' (takes effect after sign-out / reboot)"
    Add-LocalGroupMember -Group $grp -Member $me
} else { Step "$me already in '$grp'" }

# 3. Internal switch with a fixed IP (stable for KDNET + WinRM)
if (-not (Get-VMSwitch -Name $net.switchName -ErrorAction SilentlyContinue)) {
    Step "Creating internal switch $($net.switchName)"
    New-VMSwitch -Name $net.switchName -SwitchType Internal | Out-Null
}
$alias = "vEthernet ($($net.switchName))"
$ip = Get-NetIPAddress -InterfaceAlias $alias -AddressFamily IPv4 -ErrorAction SilentlyContinue
if (-not ($ip | Where-Object IPAddress -eq $net.hostIp)) {
    $ip | Remove-NetIPAddress -Confirm:$false -ErrorAction SilentlyContinue
    New-NetIPAddress -InterfaceAlias $alias -IPAddress $net.hostIp -PrefixLength $net.prefixLength | Out-Null
    Step "Host IP on $alias = $($net.hostIp)"
}
# Mark the lab network Private so the firewall rules below apply
Get-NetConnectionProfile -InterfaceAlias $alias -ErrorAction SilentlyContinue |
    Set-NetConnectionProfile -NetworkCategory Private -ErrorAction SilentlyContinue

# 4. NAT (guest internet, optional). Windows 10 supports a single NetNat.
if ($net.guestInternet) {
    $prefix = ($net.hostIp -replace '\.\d+$', '.0') + "/$($net.prefixLength)"
    $nat = Get-NetNat -ErrorAction SilentlyContinue
    if ($nat | Where-Object Name -eq $net.natName) { Step 'NAT already present' }
    elseif ($nat) { Write-Warning "Another NetNat exists ($($nat.Name)); the guest will have no internet. That does not block testing." }
    else { New-NetNat -Name $net.natName -InternalIPInterfaceAddressPrefix $prefix | Out-Null; Step "NAT $prefix created" }
}

# 5. Firewall: KDNET (UDP) from the guest to kd.exe on the host
$rule = 'KLab KDNET'
if (-not (Get-NetFirewallRule -DisplayName $rule -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -DisplayName $rule -Direction Inbound -Protocol UDP -LocalPort $cfg.kdnet.port `
        -RemoteAddress $net.guestIp -Action Allow -Profile Any | Out-Null
    Step "Firewall: UDP $($cfg.kdnet.port) allowed from $($net.guestIp)"
}

# 6. WinRM client: allow the guest IP (fallback transport when PowerShell Direct is unavailable)
try {
    if ((Get-Service WinRM).Status -ne 'Running') { Start-Service WinRM }
    $th = (Get-Item WSMan:\localhost\Client\TrustedHosts).Value
    if ($th -notmatch [regex]::Escape($net.guestIp)) {
        Set-Item WSMan:\localhost\Client\TrustedHosts -Value $net.guestIp -Concatenate -Force
        Step "TrustedHosts += $($net.guestIp)"
    }
} catch { Write-Warning "WinRM client not configured: $_ (PowerShell Direct is still available)" }

# 7. Debugging tools
$kd = Join-Path $cfg.debuggersDir 'kd.exe'
if (Test-Path $kd) { Step "kd.exe found: $kd" } else { Write-Warning "kd.exe missing ($kd): install 'Debugging Tools for Windows' (Windows SDK)." }

Step 'Host ready.'
exit 0
