#Requires -RunAsAdministrator
<#
  Phase 2 (host, admin): ISO -> VHDX (DISM apply, no interactive install) -> Gen2 VM -> unattended
  provisioning -> "clean" checkpoint. About 15-30 min with no input needed.
    .\build-vm.ps1                 # takes the largest .iso in .\iso
    .\build-vm.ps1 -IsoPath X.iso  # explicit ISO
    .\build-vm.ps1 -Force          # deletes and rebuilds an existing VM
#>
param([string]$IsoPath, [switch]$Force)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$Root = Split-Path $PSScriptRoot -Parent
$cfg  = Get-Content (Join-Path $Root 'lab.config.json') -Raw | ConvertFrom-Json
$name = $cfg.vmName
$vmDir = Join-Path $Root $cfg.vmDir
$vhd  = Join-Path $vmDir "$name.vhdx"
function Step($m) { Write-Host ("[build {0:HH:mm:ss}] {1}" -f (Get-Date), $m) -ForegroundColor Cyan }

# ---------- Preconditions ----------
if (-not (Get-VMSwitch -Name $cfg.network.switchName -ErrorAction SilentlyContinue)) { throw "Switch $($cfg.network.switchName) missing: run scripts\host-setup.ps1 first." }
$existing = Get-VM -Name $name -ErrorAction SilentlyContinue
if ($existing) {
    if (-not $Force) { throw "VM $name already exists. Re-run with -Force to rebuild it." }
    Step "Removing existing VM $name"
    Stop-VM -Name $name -TurnOff -Force -ErrorAction SilentlyContinue
    Get-VMSnapshot -VMName $name -ErrorAction SilentlyContinue | Remove-VMSnapshot -IncludeAllChildSnapshots -ErrorAction SilentlyContinue
    Remove-VM -Name $name -Force
    Start-Sleep 3
    Remove-Item $vmDir -Recurse -Force -ErrorAction SilentlyContinue
}
New-Item -ItemType Directory -Force -Path $vmDir | Out-Null

if (-not $IsoPath) {
    $iso = Get-ChildItem (Join-Path $Root $cfg.isoDir) -Filter *.iso -ErrorAction SilentlyContinue | Sort-Object Length -Descending | Select-Object -First 1
    if (-not $iso) { throw "No ISO in $($cfg.isoDir)\. Put a Windows 10/11 x64 ISO there (e.g. Windows 11 Enterprise Evaluation)." }
    $IsoPath = $iso.FullName
}
$freeGB = [math]::Round((Get-Item $vmDir).PSDrive.Free / 1GB, 1)
Step "ISO: $IsoPath | free disk space: $freeGB GB"
if ($freeGB -lt 25) { Write-Warning "Less than 25 GB free: the VHDX plus checkpoints plus dumps may fill the disk." }

# ---------- ISO -> image ----------
$img = Mount-DiskImage -ImagePath $IsoPath -PassThru
try {
    $isoDrive = ($img | Get-Volume).DriveLetter + ':'
    $wim = @("$isoDrive\sources\install.wim", "$isoDrive\sources\install.esd") | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $wim) { throw 'install.wim/esd not found in the ISO' }
    $images = Get-WindowsImage -ImagePath $wim
    $idx = [int]$cfg.imageIndex
    if ($idx -le 0) {
        foreach ($pref in $cfg.imagePreference) {
            $hit = $images | Where-Object { $_.ImageName -match $pref -and $_.ImageName -notmatch ' N$| N ' } | Select-Object -First 1
            if ($hit) { $idx = $hit.ImageIndex; break }
        }
        if ($idx -le 0) { $idx = $images[0].ImageIndex }
    }
    $info = Get-WindowsImage -ImagePath $wim -Index $idx
    $uiLang = @($info.Languages)[0]; if (-not $uiLang) { $uiLang = 'en-US' }
    Step "Image #$idx : $($info.ImageName) ($uiLang)"

    # ---------- VHDX GPT: EFI + MSR + Windows ----------
    Step "Creating VHDX $($cfg.diskGB) GB (dynamic)"
    New-VHD -Path $vhd -SizeBytes ([int64]$cfg.diskGB * 1GB) -Dynamic | Out-Null
    $disk = Mount-VHD -Path $vhd -Passthru | Get-Disk
    try {
        $used = (Get-PSDrive -PSProvider FileSystem).Name
        $free = [char[]](68..90) | Where-Object { $used -notcontains [string]$_ }
        $S = $free[-1]; $W = $free[-2]
        $dp = Join-Path $env:TEMP 'klab-diskpart.txt'
        @"
select disk $($disk.Number)
clean
convert gpt
create partition efi size=260
format quick fs=fat32 label=System
assign letter=$S
create partition msr size=16
create partition primary
format quick fs=ntfs label=Windows
assign letter=$W
exit
"@ | Set-Content $dp -Encoding ASCII
        $out = diskpart /s $dp; if ($LASTEXITCODE) { throw "diskpart failed:`n$out" }

        Step 'Applying the image (DISM) - a few minutes...'
        dism.exe /Apply-Image "/ImageFile:$wim" "/Index:$idx" "/ApplyDir:${W}:\" /Quiet
        if ($LASTEXITCODE) { throw "DISM apply failed ($LASTEXITCODE)" }
        bcdboot "${W}:\Windows" /s "${S}:" /f UEFI | Out-Null
        if ($LASTEXITCODE) { throw "bcdboot failed ($LASTEXITCODE)" }

        # ---------- Unattend + provisioning payload ----------
        Step 'Injecting unattend + provisioning scripts'
        $esc = { param($s) [Security.SecurityElement]::Escape([string]$s) }
        $xml = Get-Content (Join-Path $PSScriptRoot 'guest\unattend.template.xml') -Raw
        $vars = [ordered]@{
            COMPUTERNAME = $cfg.guest.computerName; USER = $cfg.guest.user; PASSWORD = $cfg.guest.password
            UILANG = $uiLang; KEYBOARD = $cfg.keyboard; LOCALE = $cfg.locale; TIMEZONE = $cfg.timezone
        }
        foreach ($k in $vars.Keys) { $xml = $xml.Replace("{{$k}}", (& $esc $vars[$k])) }
        New-Item -ItemType Directory -Force "${W}:\Windows\Panther", "${W}:\Windows\Setup\Scripts", "${W}:\Lab" | Out-Null
        Set-Content "${W}:\Windows\Panther\unattend.xml" $xml -Encoding UTF8
        Copy-Item (Join-Path $PSScriptRoot 'guest\SetupComplete.cmd') "${W}:\Windows\Setup\Scripts\SetupComplete.cmd"
        Copy-Item (Join-Path $PSScriptRoot 'guest\provision.ps1'), (Join-Path $PSScriptRoot 'guest\on-boot.ps1') "${W}:\Lab\"
        [ordered]@{
            user = $cfg.guest.user; guestIp = $cfg.network.guestIp; hostIp = $cfg.network.hostIp
            prefixLength = $cfg.network.prefixLength; dns = $cfg.network.dns; guestInternet = [bool]$cfg.network.guestInternet
            kdnetEnabled = [bool]$cfg.kdnet.enabled; kdnetPort = $cfg.kdnet.port; kdnetKey = $cfg.kdnet.key
        } | ConvertTo-Json | Set-Content "${W}:\Lab\guest.json" -Encoding UTF8
    } finally {
        Dismount-VHD -Path $vhd -ErrorAction SilentlyContinue
    }
} finally {
    Dismount-DiskImage -ImagePath $IsoPath | Out-Null
}

# ---------- Gen2 VM ----------
Step "Creating VM $name ($($cfg.cpuCount) vCPU, $($cfg.memoryGB) GB static RAM)"
New-VM -Name $name -Generation 2 -MemoryStartupBytes ([int64]$cfg.memoryGB * 1GB) -VHDPath $vhd -SwitchName $cfg.network.switchName -Path $vmDir | Out-Null
Set-VMProcessor -VMName $name -Count $cfg.cpuCount
Set-VMFirmware -VMName $name -EnableSecureBoot Off          # required for testsigning / unsigned drivers
Set-VM -Name $name -CheckpointType Standard -AutomaticCheckpointsEnabled $false `
       -AutomaticStartAction Nothing -AutomaticStopAction TurnOff
# Memoire dynamique : l'hote peut avoir moins de 4 Go libres au demarrage
Set-VMMemory -VMName $name -DynamicMemoryEnabled $true -StartupBytes 2GB -MinimumBytes 1GB -MaximumBytes ([int64]$cfg.memoryGB * 1GB)
# Guest Service Interface via son GUID : le nom du service est localise (echec sur OS non anglais)
Get-VMIntegrationService -VMName $name | Where-Object { $_.Id -like '*6C09BB55-D683-4DA0-8931-C9BF705F6480' } | Enable-VMIntegrationService
Set-VMNetworkAdapter -VMName $name -StaticMacAddress '00-15-5D-4B-4C-01'

# ---------- First boot + provisioning ----------
$cred = New-Object PSCredential($cfg.guest.user, (ConvertTo-SecureString $cfg.guest.password -AsPlainText -Force))
function Wait-GuestFile([string]$path, [int]$minutes) {
    $deadline = (Get-Date).AddMinutes($minutes)
    while ((Get-Date) -lt $deadline) {
        try {
            $s = New-PSSession -VMName $name -Credential $cred -ErrorAction Stop
            $ok = Invoke-Command -Session $s -ScriptBlock { param($p) Test-Path $p } -ArgumentList $path
            Remove-PSSession $s
            if ($ok) { return $true }
        } catch { }
        Start-Sleep 15
    }
    return $false
}
Step 'Starting VM: Windows setup + provisioning (10-25 min)...'
Start-VM -Name $name
if (-not (Wait-GuestFile 'C:\Lab\provisioned.flag' 45)) { throw 'Timeout: provisioning not finished (check the VM console in Hyper-V Manager).' }
Step 'Provisioning done, waiting for the reboot...'
Start-Sleep 30
if (-not (Wait-GuestFile 'C:\Lab\boot.json' 15)) { throw 'Timeout: the VM did not come back after the reboot.' }

# Logs to the host for audit
$art = Join-Path $Root 'Artifacts'; New-Item -ItemType Directory -Force $art | Out-Null
try {
    $s = New-PSSession -VMName $name -Credential $cred
    Copy-Item -FromSession $s 'C:\Lab\provision.log', 'C:\Lab\boot.json' -Destination $art -ErrorAction SilentlyContinue
    Remove-PSSession $s
} catch { }

Step 'Letting the system settle (90 s) before the checkpoint...'
Start-Sleep 90
Checkpoint-VM -Name $name -SnapshotName $cfg.cleanSnapshot
Step "Checkpoint '$($cfg.cleanSnapshot)' created (running state: restores in a few seconds)."
Step 'VM ready. Check: .\lab.cmd doctor'
