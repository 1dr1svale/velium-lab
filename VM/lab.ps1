<#
  KLab - CLI for driving the kernel test VM. Designed for AI agents:
    * each call prints ONE JSON object on stdout: { ok, command, data, error, hint, ms }
    * exit code 0 = ok, 1 = failure
    * no prompts and no extra console output
  Run `lab help` for the command list. Full guide: AGENTS.md
#>
[CmdletBinding(PositionalBinding = $false)]
param(
    [Parameter(Position = 0)][string]$Command = 'help',
    [Parameter(Position = 1)][string]$Arg1,
    [Parameter(Position = 2)][string]$Arg2,
    [int]$Timeout = 0,
    [string]$CodeB64,
    [string]$Name,
    [string]$Test,
    [string]$TestArgs = '',
    [string]$Out,
    [string]$SymPath,
    [string]$VerifierFlags = '/standard',
    [int]$Tail = 200,
    [int]$Minutes = 30,
    [switch]$Force,
    [switch]$NoRevert,
    [switch]$Verifier,
    [switch]$Mini,
    [switch]$Keep,
    [switch]$AutoBreak,
    [switch]$NoUnload
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$WarningPreference = 'SilentlyContinue'
$VerbosePreference = 'SilentlyContinue'
$InformationPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch { }

$Root = $PSScriptRoot
$Cfg = Get-Content (Join-Path $Root 'lab.config.json') -Raw | ConvertFrom-Json
$VM = $Cfg.vmName
$Started = Get-Date
$script:Hint = $null

# =====================================================================================
# Helpers
# =====================================================================================
function Resolve-LabPath([string]$p) { if ([IO.Path]::IsPathRooted($p)) { $p } else { Join-Path $Root $p } }
function Resolve-HostFile([string]$p) {
    if (-not $p) { throw 'host path missing' }
    $c = if ([IO.Path]::IsPathRooted($p)) { $p } else { Join-Path (Get-Location) $p }
    if (-not (Test-Path $c)) { $c2 = Join-Path $Root $p; if (Test-Path $c2) { $c = $c2 } else { throw "host file not found: $p" } }
    (Resolve-Path $c).Path
}
function New-RunDir([string]$prefix) {
    $d = Join-Path (Resolve-LabPath 'Artifacts') ("{0}-{1:yyyyMMdd-HHmmss}" -f $prefix, (Get-Date))
    New-Item -ItemType Directory -Force -Path $d | Out-Null; $d
}
function Get-Cred { New-Object PSCredential($Cfg.guest.user, (ConvertTo-SecureString $Cfg.guest.password -AsPlainText -Force)) }
function Get-LabVM { $v = Get-VM -Name $VM -ErrorAction SilentlyContinue; if (-not $v) { throw "VM '$VM' not found (build it: setup.cmd)" }; $v }

function New-LabSession {
    $cred = Get-Cred
    try { return New-PSSession -VMName $VM -Credential $cred -ErrorAction Stop } catch { $e1 = $_.Exception.Message }
    try { return New-PSSession -ComputerName $Cfg.network.guestIp -Credential $cred -ErrorAction Stop } catch { $e2 = $_.Exception.Message }
    throw "guest unreachable. PowerShell Direct: $e1 | WinRM: $e2"
}

# Runs a scriptblock in the guest with a timeout. Never throws for remote errors: returns a status object.
function Invoke-Guest {
    param([scriptblock]$Script, [object[]]$ArgumentList = @(), [int]$TimeoutSec = 300)
    $s = New-LabSession
    try {
        $job = Invoke-Command -Session $s -ScriptBlock $Script -ArgumentList $ArgumentList -AsJob
        if (-not (Wait-Job $job -Timeout $TimeoutSec)) {
            Stop-Job $job -ErrorAction SilentlyContinue
            return [pscustomobject]@{ result = $null; timedOut = $true; lost = $false; error = "timeout after ${TimeoutSec}s" }
        }
        $errs = $null
        $res = Receive-Job $job -ErrorAction SilentlyContinue -ErrorVariable errs
        $lost = [bool]($errs | Where-Object { $_.Exception -is [System.Management.Automation.Remoting.PSRemotingTransportException] -or "$_" -match 'pipeline has been stopped|connection.*(closed|broken|lost)|virtual machine.*(stopped|shut|turned)' })
        $msg = if ($errs) { ($errs | ForEach-Object { "$_" }) -join ' | ' } else { $null }
        return [pscustomobject]@{ result = $res; timedOut = $false; lost = $lost; error = $msg }
    } finally {
        Remove-PSSession $s -ErrorAction SilentlyContinue
    }
}

# Remote wrapper: runs arbitrary PowerShell code, separating stdout / stderr / exit code.
$RemoteRunner = {
    param([string]$code, [string]$cwd)
    if ($cwd -and (Test-Path $cwd)) { Set-Location $cwd }
    # The code goes through a temp .ps1: `exit N` then works and sets the exit code.
    New-Item -ItemType Directory -Force 'C:\Lab\tmp' | Out-Null
    $file = 'C:\Lab\tmp\exec-' + [guid]::NewGuid().ToString('N') + '.ps1'
    Set-Content -Path $file -Value $code -Encoding UTF8
    $global:LASTEXITCODE = 0
    $errs = New-Object System.Collections.Generic.List[string]
    $outs = New-Object System.Collections.Generic.List[string]
    $threw = $false
    try {
        $items = @(& $file 2>&1)
        foreach ($i in $items) {
            if ($i -is [System.Management.Automation.ErrorRecord]) { $errs.Add($i.ToString()) }
            else { $outs.Add((($i | Out-String -Width 4096).TrimEnd())) }
        }
    } catch { $threw = $true; $errs.Add($_.ToString()) }
    finally { Remove-Item $file -Force -ErrorAction SilentlyContinue }
    $ec = $global:LASTEXITCODE; if ($null -eq $ec) { $ec = 0 }; if ($threw -and $ec -eq 0) { $ec = 1 }
    [pscustomobject]@{ stdout = ($outs -join "`n"); stderr = ($errs -join "`n"); exitCode = $ec; threw = $threw }
}

function Invoke-GuestCode([string]$code, [int]$TimeoutSec = 300, [string]$cwd = $Cfg.guest.testDir) {
    $r = Invoke-Guest -Script $RemoteRunner -ArgumentList @($code, $cwd) -TimeoutSec $TimeoutSec
    $o = [ordered]@{ stdout = ''; stderr = ''; exitCode = $null; timedOut = $r.timedOut; guestLost = $r.lost }
    if ($r.result) { $o.stdout = $r.result.stdout; $o.stderr = $r.result.stderr; $o.exitCode = $r.result.exitCode }
    if ($r.error) { $o.stderr = (@($o.stderr, $r.error) | Where-Object { $_ }) -join "`n" }
    [pscustomobject]$o
}

function Get-BootInfo {
    $r = Invoke-Guest -TimeoutSec 30 -Script { if (Test-Path C:\Lab\boot.json) { Get-Content C:\Lab\boot.json -Raw } }
    if ($r.result) { $r.result | ConvertFrom-Json } else { $null }
}

function Wait-Ready([int]$TimeoutSec = 300, [string]$NotBootTime) {
    $deadline = (Get-Date).AddSeconds($TimeoutSec); $last = $null
    while ((Get-Date) -lt $deadline) {
        $v = Get-LabVM
        if ($v.State -ne 'Running') { $last = "VM state = $($v.State)"; Start-Sleep 3; continue }
        try {
            $b = Get-BootInfo
            if ($b) {
                if (-not $NotBootTime -or $b.bootTime -ne $NotBootTime) { return $b }
                $last = 'waiting for the reboot'
            } else { $last = 'boot in progress (boot.json missing)' }
        } catch { $last = $_.Exception.Message }
        Start-Sleep 5
    }
    throw "wait-ready timeout (${TimeoutSec}s): $last"
}

function Start-LabVM([int]$TimeoutSec = 300) {
    $v = Get-LabVM
    if ($v.State -ne 'Running') { Start-VM -Name $VM }
    Wait-Ready $TimeoutSec
}

function Restore-Clean([string]$snap) {
    if (-not $snap) { $snap = $Cfg.cleanSnapshot }
    $s = Get-VMSnapshot -VMName $VM -Name $snap -ErrorAction SilentlyContinue
    if (-not $s) { throw "checkpoint '$snap' not found" }
    Restore-VMSnapshot -VMSnapshot $s -Confirm:$false
    Start-LabVM 300
}

# Bugchecks reported by the guest to the hypervisor (host-side, no need to wait for the dump)
function Get-HostCrashEvents([datetime]$Since) {
    $ev = Get-WinEvent -FilterHashtable @{ LogName = 'Microsoft-Windows-Hyper-V-Worker-Admin'; Id = 18590; StartTime = $Since } -ErrorAction SilentlyContinue
    @($ev | Where-Object { $_.Message -match [regex]::Escape($VM) } | ForEach-Object {
        $codes = [regex]::Matches($_.Message, 'ErrorCode\d:\s*(0x[0-9A-Fa-f]+)') | ForEach-Object { $_.Groups[1].Value }
        [ordered]@{ time = $_.TimeCreated.ToString('o'); bugcheck = @($codes)[0]; params = @($codes | Select-Object -Skip 1); message = $_.Message }
    })
}

# After losing the guest: crash or not? Waits up to $sec seconds.
function Test-GuestCrashed([datetime]$Since, [string]$BootTime, [int]$sec = 90) {
    $deadline = (Get-Date).AddSeconds($sec)
    while ((Get-Date) -lt $deadline) {
        $ev = Get-HostCrashEvents $Since
        if ($ev.Count) { return [ordered]@{ crashed = $true; how = 'hyperv-crash-event'; events = $ev } }
        if (Test-KdBrokenIn) { return [ordered]@{ crashed = $true; how = 'kd-broken-in'; events = @() } }
        try {
            $b = Get-BootInfo
            if ($b -and $b.bootTime -ne $BootTime) { return [ordered]@{ crashed = $true; how = 'guest-rebooted'; events = @() } }
            if ($b) { return [ordered]@{ crashed = $false; how = 'guest-alive'; events = @() } }
        } catch { }
        Start-Sleep 5
    }
    [ordered]@{ crashed = $true; how = 'guest-unresponsive'; events = @() }
}

function Get-SymPath([string[]]$extra) {
    $cache = Resolve-LabPath $Cfg.symbolCache
    $parts = @("srv*$cache*https://msdl.microsoft.com/download/symbols")
    foreach ($p in @($Cfg.extraSymbolPaths) + @($extra) + @($SymPath)) { if ($p) { $parts += (Resolve-LabPath $p) } }
    $parts -join ';'
}

function Invoke-DumpAnalysis([string]$dump, [string]$outDir, [string[]]$extraSym) {
    $kd = Join-Path $Cfg.debuggersDir 'kd.exe'
    if (-not (Test-Path $kd)) { throw "kd.exe not found: $kd" }
    $log = Join-Path $outDir 'analyze.txt'
    $cmds = '.symopt+0x40; !analyze -v; .echo ===KLAB-THREAD===; !thread; .echo ===KLAB-MODULES===; lm t n; q'
    $kdArgs = "-z `"$dump`" -y `"$(Get-SymPath $extraSym)`" -c `"$cmds`" -logo `"$log`""
    $p = Start-Process -FilePath $kd -ArgumentList $kdArgs -NoNewWindow -PassThru -RedirectStandardOutput (Join-Path $outDir 'kd.stdout.txt')
    if (-not $p.WaitForExit(600000)) { $p.Kill(); throw 'kd -z: timeout 10 min' }
    $t = Get-Content $log -Raw
    function F([string]$k) { if ($t -match "(?m)^$k\s*:\s*(.+?)\s*$") { $Matches[1] } else { $null } }
    $name = if ($t -match '(?m)^([A-Z][A-Z0-9_]{5,}) \(([0-9a-f]+)\)\s*$') { $Matches[1] } else { $null }
    $stack = @()
    if ($t -match '(?ms)^STACK_TEXT:\s*\r?\n(.*?)\r?\n\s*\r?\n') {
        $stack = $Matches[1] -split '\r?\n' | Select-Object -First 25 | ForEach-Object { ($_ -split ' : ')[-1].Trim() }
    }
    [ordered]@{
        bugcheckName = $name
        bugcheckCode = F 'BUGCHECK_CODE'
        p1 = F 'BUGCHECK_P1'; p2 = F 'BUGCHECK_P2'; p3 = F 'BUGCHECK_P3'; p4 = F 'BUGCHECK_P4'
        module = F 'MODULE_NAME'; image = F 'IMAGE_NAME'; symbol = F 'SYMBOL_NAME'
        process = F 'PROCESS_NAME'; failureBucket = F 'FAILURE_BUCKET_ID'
        sourceFile = F 'FAULTING_SOURCE_FILE'; sourceLine = F 'FAULTING_SOURCE_LINE_NUMBER'
        stack = $stack
        fullLog = $log
    }
}

# Pulls the newest guest dump (kernel by default, -Mini for the minidump) into $outDir
function Get-GuestDump([string]$outDir, [switch]$mini, [switch]$keep) {
    $s = New-LabSession
    try {
        $info = Invoke-Command -Session $s -ArgumentList ([bool]$mini) -ScriptBlock {
            param($mini)
            $files = if ($mini) { Get-ChildItem C:\Windows\Minidump\*.dmp -ErrorAction SilentlyContinue } else { Get-Item C:\Windows\MEMORY.DMP -ErrorAction SilentlyContinue }
            if (-not $files -and -not $mini) { $files = Get-ChildItem C:\Windows\Minidump\*.dmp -ErrorAction SilentlyContinue }
            $f = $files | Sort-Object LastWriteTime -Descending | Select-Object -First 1
            if ($f) { [pscustomobject]@{ path = $f.FullName; size = $f.Length; time = $f.LastWriteTime.ToString('o') } }
        }
        if (-not $info) { throw 'no dump found in the guest (C:\Windows\MEMORY.DMP / Minidump)' }
        Copy-Item -FromSession $s -Path $info.path -Destination $outDir -Force
        if (-not $keep) { Invoke-Command -Session $s -ArgumentList $info.path -ScriptBlock { param($p) Remove-Item $p -Force -ErrorAction SilentlyContinue } }
        [ordered]@{ guestPath = $info.path; hostPath = (Join-Path $outDir (Split-Path $info.path -Leaf)); sizeMB = [math]::Round($info.size / 1MB, 1); time = $info.time }
    } finally { Remove-PSSession $s -ErrorAction SilentlyContinue }
}

# Waits until a dump written after a BSOD becomes available (the guest reboots, then the dump file appears)
function Wait-DumpAfterCrash([string]$bootTime, [int]$TimeoutSec = 600) {
    $b = Wait-Ready $TimeoutSec $bootTime
    for ($i = 0; $i -lt 24; $i++) {
        $r = Invoke-Guest -TimeoutSec 30 -Script {
            $f = @(Get-Item C:\Windows\MEMORY.DMP -ErrorAction SilentlyContinue) + @(Get-ChildItem C:\Windows\Minidump\*.dmp -ErrorAction SilentlyContinue)
            $f = $f | Where-Object { $_ } | Sort-Object LastWriteTime -Descending | Select-Object -First 1
            if ($f) { try { $h = [IO.File]::Open($f.FullName, 'Open', 'Read', 'None'); $h.Close(); $true } catch { $false } } else { $false }
        }
        if ($r.result) { return $b }
        Start-Sleep 5
    }
    $b
}

function Save-Screenshot([string]$path) {
    Add-Type -AssemblyName System.Drawing
    $ns = 'root\virtualization\v2'
    $cs = Get-WmiObject -Namespace $ns -Class Msvm_ComputerSystem -Filter "ElementName='$VM'"
    if (-not $cs) { throw "VM '$VM' not visible in WMI" }
    $vssd = $cs.GetRelated('Msvm_VirtualSystemSettingData') | Where-Object { $_.VirtualSystemType -eq 'Microsoft:Hyper-V:System:Realized' } | Select-Object -First 1
    $head = $cs.GetRelated('Msvm_VideoHead') | Select-Object -First 1
    $w = [int]$head.CurrentHorizontalResolution; $h = [int]$head.CurrentVerticalResolution
    if ($w -le 0 -or $h -le 0) { $w = 1024; $h = 768 }
    $svc = Get-WmiObject -Namespace $ns -Class Msvm_VirtualSystemManagementService
    $bytes = $svc.GetVirtualSystemThumbnailImage($vssd, $w, $h).ImageData
    if (-not $bytes) { throw 'empty capture (VM off?)' }
    $bmp = New-Object System.Drawing.Bitmap($w, $h, [System.Drawing.Imaging.PixelFormat]::Format16bppRgb565)
    $data = $bmp.LockBits((New-Object System.Drawing.Rectangle(0, 0, $w, $h)), 'WriteOnly', $bmp.PixelFormat)
    for ($y = 0; $y -lt $h; $y++) {
        [Runtime.InteropServices.Marshal]::Copy($bytes, $y * $w * 2, [IntPtr]($data.Scan0.ToInt64() + $y * $data.Stride), $w * 2)
    }
    $bmp.UnlockBits($data); $bmp.Save($path, [System.Drawing.Imaging.ImageFormat]::Png); $bmp.Dispose()
    [ordered]@{ path = $path; width = $w; height = $h }
}

# ---------- kd broker (python) ----------
function Invoke-Kd([string]$action, [string[]]$extra = @()) {
    $py = $Cfg.python
    $script = Join-Path $Root 'scripts\kdbroker.py'
    $out = & $py -I $script $action --root $Root @extra 2>&1 | Out-String
    try { $out | ConvertFrom-Json } catch { [pscustomobject]@{ ok = $false; error = "kdbroker: $out" } }
}
function Test-KdBrokenIn {
    $f = Join-Path $Root 'Artifacts\kd\broker.json'
    if (-not (Test-Path $f)) { return $false }
    try { $st = Invoke-Kd 'status'; return [bool]($st.ok -and $st.data.atPrompt) } catch { return $false }
}

function Get-GuestEvents([datetime]$Since) {
    $r = Invoke-Guest -TimeoutSec 60 -ArgumentList $Since -Script {
        param($since)
        $sys = Get-WinEvent -FilterHashtable @{ LogName = 'System'; Level = 1, 2, 3; StartTime = $since } -MaxEvents 40 -ErrorAction SilentlyContinue
        $ci = Get-WinEvent -FilterHashtable @{ LogName = 'Microsoft-Windows-CodeIntegrity/Operational'; StartTime = $since } -MaxEvents 20 -ErrorAction SilentlyContinue
        $f = { param($e) [pscustomobject]@{ time = $e.TimeCreated.ToString('o'); id = $e.Id; source = $e.ProviderName; level = $e.LevelDisplayName; msg = ($e.Message -split "`r?`n")[0] } }
        [pscustomobject]@{ system = @($sys | ForEach-Object { & $f $_ }); codeIntegrity = @($ci | ForEach-Object { & $f $_ }) }
    }
    $r.result
}

function Get-DriverName([string]$path) { if ($Name) { $Name } else { [IO.Path]::GetFileNameWithoutExtension($path) } }

# Copies a driver (.sys + .pdb/.inf/.cat siblings) into C:\Tests\drivers\<name>\ and creates the service
function Install-Driver([string]$hostPath) {
    $n = Get-DriverName $hostPath
    $dir = Split-Path $hostPath -Parent
    $base = [IO.Path]::GetFileNameWithoutExtension($hostPath)
    $ext = [IO.Path]::GetExtension($hostPath).ToLower()
    $gdir = "$($Cfg.guest.testDir)\drivers\$n"
    $s = New-LabSession
    try {
        Invoke-Command -Session $s -ArgumentList $gdir -ScriptBlock { param($d) New-Item -ItemType Directory -Force $d | Out-Null }
        $files = if ($ext -eq '.inf') { Get-ChildItem $dir -File | Where-Object { $_.Extension -in '.inf', '.sys', '.cat', '.dll', '.pdb' } }
                 else { Get-ChildItem $dir -File | Where-Object { $_.BaseName -eq $base -and $_.Extension -in '.sys', '.pdb', '.inf', '.cat' } }
        foreach ($f in $files) { Copy-Item -ToSession $s -Path $f.FullName -Destination $gdir -Force }
        # Test certificate (scripts\sign-driver.ps1) -> trusted in the guest
        $cer = Join-Path $Root 'shared\klab-test.cer'
        if (Test-Path $cer) {
            Copy-Item -ToSession $s -Path $cer -Destination 'C:\Lab\klab-test.cer' -Force
            Invoke-Command -Session $s -ScriptBlock { certutil -f -addstore Root C:\Lab\klab-test.cer | Out-Null; certutil -f -addstore TrustedPublisher C:\Lab\klab-test.cer | Out-Null }
        }
    } finally { Remove-PSSession $s -ErrorAction SilentlyContinue }
    $gfile = "$gdir\" + (Split-Path $hostPath -Leaf)
    if ($ext -eq '.inf') {
        $code = "pnputil /add-driver '$gfile' /install"
    } else {
        $code = @"
`$null = sc.exe query '$n' 2>&1
if (`$LASTEXITCODE -eq 0) { sc.exe stop '$n' 2>&1 | Out-Null; sc.exe config '$n' binPath= '$gfile' }
else { sc.exe create '$n' type= kernel start= demand error= normal binPath= '$gfile' }
"@
    }
    $r = Invoke-GuestCode $code 120
    [ordered]@{ name = $n; guestPath = $gfile; files = @($files | ForEach-Object Name); output = $r.stdout; stderr = $r.stderr; exitCode = $r.exitCode }
}

# sc start/stop with parsed state and Win32 code (577 = bad signature, 1275 = blocked, 2 = file not found...)
function Invoke-ScAction([string]$action, [string]$n, [int]$TimeoutSec = 120) {
    $r = Invoke-GuestCode "sc.exe $action '$n'; `$c = `$LASTEXITCODE; sc.exe query '$n'; exit `$c" $TimeoutSec
    $state = if ($r.stdout -match 'STATE\s+:\s+\d+\s+(\w+)') { $Matches[1] } else { $null }
    $win32 = if ($r.stdout -match 'FAILED (\d+)') { [int]$Matches[1] } else { $r.exitCode }
    [ordered]@{ action = $action; state = $state; win32 = $win32; ok = ($r.exitCode -eq 0); timedOut = $r.timedOut; guestLost = $r.guestLost; output = $r.stdout; stderr = $r.stderr }
}
$Win32Hints = @{
    577  = 'Invalid signature: test-sign the driver (signtool + test cert) or check that testsigning is on (lab status).'
    1275 = 'Driver blocked (blocklist/HVCI/policy): see the codeIntegrity events (lab events).'
    2    = 'File not found: check binPath.'
    1058 = 'Service disabled.'
    1056 = 'Already running.'
    31   = 'DriverEntry returned an error (NTSTATUS failure).'
    1060 = 'Service does not exist: run driver install first.'
    193  = 'Invalid image (wrong architecture / corrupt PE).'
}

# =====================================================================================
# Commands
# =====================================================================================
$Commands = [ordered]@{
    'help'            = 'List commands'
    'doctor'          = 'Check host + VM (permissions, switch, kd, disk, checkpoint)'
    'status'          = 'VM state, guest reachable, boot config, checkpoints, kd, recent crashes'
    'start'           = 'Start the VM and wait until it is ready'
    'stop'            = 'Stop the VM (-Force = power off)'
    'restart'         = 'Restart the guest and wait (-Force = hard reset)'
    'wait'            = 'Wait until the guest is reachable (-Timeout s)'
    'revert [name]'   = 'Restore a checkpoint (default: clean) and restart - a few seconds'
    'snapshot <name>' = 'Create a checkpoint of the current state'
    'snapshots'       = 'List checkpoints'
    'snapshot-delete <name>' = 'Delete a checkpoint'
    'sign <host.sys>' = 'Test-sign a driver on the host (KLab cert, auto-imported into the guest on install)'
    'exec "<ps code>"'= 'Run PowerShell in the guest (or -CodeB64). Returns stdout/stderr/exitCode'
    'exec-file <host.ps1>' = 'Push a .ps1 and run it in the guest (-TestArgs "...")'
    'push <host> [guest]'  = 'Copy a file/folder to the guest (default C:\Tests\)'
    'pull <guest> [host]'  = 'Copy from the guest to the host (default Artifacts\pulled\)'
    'driver install <.sys|.inf>' = 'Push + create the kernel service (-Name)'
    'driver start|stop|remove|query <name>' = 'Control a driver (sc), parsed errors'
    'driver list'     = 'Drivers installed from C:\Tests'
    'verifier on <x.sys>|off|query' = 'Driver Verifier (-VerifierFlags, -Force = reboot now)'
    'cycle <.sys> [-Test t.ps1|exe]' = 'FULL TEST: revert, install, load, test, unload, crash detection + analysis'
    'crash-check'     = 'Bugchecks (host Hyper-V events + guest), dumps present (-Minutes)'
    'dumps'           = 'List dumps in the guest'
    'analyze [host.dmp]' = 'Pull the latest dump + kd !analyze -v -> JSON summary (-Mini, -Keep)'
    'nmi'             = 'Inject an NMI: forces a BSOD + dump when the guest hangs'
    'events'          = 'System + CodeIntegrity events from the guest (-Minutes)'
    'screenshot'      = 'Guest screen capture -> PNG (-Out)'
    'kd-start'        = 'Start the KDNET broker (live kernel debugger, DbgPrint capture)'
    'kd-status'       = 'Broker state (connected, broken in, last bugcheck)'
    'kd-cmd "<cmd>"'  = 'kd command (target must be broken in, or -AutoBreak)'
    'kd-break'        = 'Break into the target'
    'kd-go'           = 'Resume the target (g)'
    'kd-log'          = 'Tail of the kd log / DbgPrint (-Tail n)'
    'kd-stop'         = 'Stop the broker'
    'info'            = 'Config, paths and conventions'
}

function Cmd-Doctor {
    $checks = [ordered]@{}
    $checks.hyperVModule = [bool](Get-Command Get-VM -ErrorAction SilentlyContinue)
    $checks.hyperVPermission = $false; $checks.switch = $false; $v = $null
    if ($checks.hyperVModule) {
        try { $null = Get-VM -ErrorAction Stop; $checks.hyperVPermission = $true } catch { }
        $checks.switch = [bool](Get-VMSwitch -Name $Cfg.network.switchName -ErrorAction SilentlyContinue)
        $v = Get-VM -Name $VM -ErrorAction SilentlyContinue
    }
    $checks.vmExists = [bool]$v
    $checks.vmState = if ($v) { "$($v.State)" } else { $null }
    $checks.cleanCheckpoint = [bool]($v -and (Get-VMSnapshot -VMName $VM -Name $Cfg.cleanSnapshot -ErrorAction SilentlyContinue))
    $checks.kd = Test-Path (Join-Path $Cfg.debuggersDir 'kd.exe')
    $checks.python = [bool](Get-Command $Cfg.python -ErrorAction SilentlyContinue)
    $checks.iso = @(Get-ChildItem (Resolve-LabPath $Cfg.isoDir) -Filter *.iso -ErrorAction SilentlyContinue | ForEach-Object Name)
    $checks.freeDiskGB = [math]::Round((Get-Item $Root).PSDrive.Free / 1GB, 1)
    if ($v -and $v.State -eq 'Running') {
        try { $b = Get-BootInfo; $checks.guestReachable = [bool]$b; $checks.testsigning = $b.testsigning; $checks.kdnetConfigured = $b.debug } catch { $checks.guestReachable = $false; $checks.guestError = $_.Exception.Message }
    }
    $problems = @()
    if (-not $checks.hyperVModule) { $problems += 'Hyper-V not installed: setup.cmd' }
    elseif (-not $checks.hyperVPermission) { $problems += 'No Hyper-V permission: sign out/in (Hyper-V Administrators group) or run the terminal as admin' }
    if (-not $checks.vmExists) { $problems += 'VM missing: put an ISO in iso\ then setup.cmd' }
    elseif (-not $checks.cleanCheckpoint) { $problems += "Checkpoint '$($Cfg.cleanSnapshot)' missing: lab snapshot $($Cfg.cleanSnapshot) once the VM is clean" }
    if (-not $checks.kd) { $problems += 'kd.exe missing (Debugging Tools for Windows)' }
    if ($checks.freeDiskGB -lt 10) { $problems += "Low disk space ($($checks.freeDiskGB) GB)" }
    $checks.problems = $problems
    $checks.ready = ($problems.Count -eq 0)
    $checks
}

function Cmd-Status {
    $v = Get-LabVM
    $d = [ordered]@{
        vm = $VM; state = "$($v.State)"; uptime = "$($v.Uptime)"; cpuUsage = $v.CPUUsage
        memoryMB = [math]::Round($v.MemoryAssigned / 1MB)
        heartbeat = (Get-VMIntegrationService -VMName $VM -Name Heartbeat -ErrorAction SilentlyContinue).PrimaryStatusDescription
        currentCheckpoint = $v.ParentSnapshotName
        checkpoints = @(Get-VMSnapshot -VMName $VM -ErrorAction SilentlyContinue | ForEach-Object Name)
        guest = $null; kd = $null
        recentCrashes = @(Get-HostCrashEvents (Get-Date).AddMinutes(-$Minutes) | ForEach-Object { [ordered]@{ time = $_.time; bugcheck = $_.bugcheck; params = $_.params } })
    }
    if ($v.State -eq 'Running') { try { $d.guest = Get-BootInfo } catch { $d.guest = "unreachable: $($_.Exception.Message)" } }
    if (Test-Path (Join-Path $Root 'Artifacts\kd\broker.json')) { $d.kd = (Invoke-Kd 'status').data }
    if ($d.kd -and $d.kd.atPrompt) { $script:Hint = 'kd: target is broken in (bugcheck or breakpoint). Use kd-cmd then kd-go.' }
    $d
}

function Cmd-Exec {
    $code = if ($CodeB64) { [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($CodeB64)) } else { $Arg1 }
    if (-not $code) { throw 'exec "<powershell code>" or -CodeB64 <base64 utf8>' }
    $t = if ($Timeout) { $Timeout } else { 300 }
    $b0 = $null; try { $b0 = (Get-BootInfo).bootTime } catch { }
    $t0 = Get-Date
    $r = Invoke-GuestCode $code $t
    $d = [ordered]@{ stdout = $r.stdout; stderr = $r.stderr; exitCode = $r.exitCode; timedOut = $r.timedOut; guestLost = $r.guestLost }
    if ($r.guestLost -or $r.timedOut) {
        $c = Test-GuestCrashed $t0 $b0 60
        $d.crash = $c
        if ($c.crashed) { $script:Hint = 'The guest crashed: lab analyze (pull + analyze the dump) or kd-cmd "!analyze -v" if kd is attached.' }
        elseif ($r.timedOut) { $script:Hint = 'Timeout: the command is still running or the guest hangs. lab screenshot / lab nmi to force a dump.' }
    }
    $script:Ok = (-not $r.timedOut) -and (-not $r.guestLost) -and ($r.exitCode -eq 0)
    $d
}

function Cmd-Push {
    $src = Resolve-HostFile $Arg1
    $dst = if ($Arg2) { $Arg2 } else { $Cfg.guest.testDir + '\' }
    $s = New-LabSession
    try {
        $dirTarget = if ($dst.EndsWith('\')) { $dst } else { Split-Path $dst -Parent }
        Invoke-Command -Session $s -ArgumentList $dirTarget -ScriptBlock { param($d) if ($d) { New-Item -ItemType Directory -Force $d | Out-Null } }
        Copy-Item -ToSession $s -Path $src -Destination $dst -Recurse -Force
    } finally { Remove-PSSession $s -ErrorAction SilentlyContinue }
    $leaf = Split-Path $src -Leaf
    [ordered]@{ source = $src; guestPath = $(if ($dst.EndsWith('\')) { "$dst$leaf" } else { $dst }) }
}

function Cmd-Pull {
    if (-not $Arg1) { throw 'pull <guest path> [host dir]' }
    $dst = if ($Arg2) { $Arg2 } else { Resolve-LabPath 'Artifacts\pulled' }
    New-Item -ItemType Directory -Force $dst | Out-Null
    $s = New-LabSession
    try { Copy-Item -FromSession $s -Path $Arg1 -Destination $dst -Recurse -Force } finally { Remove-PSSession $s -ErrorAction SilentlyContinue }
    [ordered]@{ guestPath = $Arg1; hostPath = (Join-Path (Resolve-Path $dst).Path (Split-Path $Arg1 -Leaf)) }
}

function Cmd-Driver {
    switch ($Arg1) {
        'install' { $r = Install-Driver (Resolve-HostFile $Arg2); $script:Ok = ($r.exitCode -eq 0); return $r }
        'start' {
            $b0 = (Get-BootInfo).bootTime; $t0 = Get-Date
            $r = Invoke-ScAction 'start' $Arg2
            if ($r.guestLost -or $r.timedOut) { $r.crash = Test-GuestCrashed $t0 $b0 90; if ($r.crash.crashed) { $script:Hint = 'Crash while loading: lab analyze' } }
            elseif (-not $r.ok -and $Win32Hints.ContainsKey([int]$r.win32)) { $script:Hint = $Win32Hints[[int]$r.win32] }
            $script:Ok = $r.ok -and $r.state -eq 'RUNNING'; return $r
        }
        'stop' {
            $b0 = (Get-BootInfo).bootTime; $t0 = Get-Date
            $r = Invoke-ScAction 'stop' $Arg2
            if ($r.guestLost -or $r.timedOut) { $r.crash = Test-GuestCrashed $t0 $b0 90 }
            $script:Ok = $r.ok; return $r
        }
        'remove' { $r = Invoke-GuestCode "sc.exe stop '$Arg2' 2>&1 | Out-Null; sc.exe delete '$Arg2'" 60; $script:Ok = ($r.exitCode -eq 0); return $r }
        'query' { $r = Invoke-GuestCode "sc.exe query '$Arg2'; sc.exe qc '$Arg2'" 60; return $r }
        'list' {
            $r = Invoke-Guest -TimeoutSec 60 -Script { Get-CimInstance Win32_SystemDriver | Where-Object { $_.PathName -like '*\Tests\*' } | ForEach-Object { [pscustomobject]@{ name = $_.Name; state = $_.State; path = $_.PathName; startMode = $_.StartMode } } }
            return @($r.result | Select-Object name, state, path, startMode)
        }
        default { throw 'driver install <host .sys|.inf> | start|stop|remove|query <name> | list' }
    }
}

function Cmd-Verifier {
    switch ($Arg1) {
        'on' {
            if (-not $Arg2) { throw 'verifier on <driver.sys>' }
            $sys = if ($Arg2 -like '*.sys') { $Arg2 } else { "$Arg2.sys" }
            $r = Invoke-GuestCode "verifier.exe $VerifierFlags /driver $sys" 60
            if ($Force) { $b0 = (Get-BootInfo).bootTime; Invoke-GuestCode 'Restart-Computer -Force' 30 | Out-Null; $r | Add-Member boot (Wait-Ready 600 $b0) }
            else { $script:Hint = 'Verifier active after reboot: lab restart (or add -Force)' }
            return $r
        }
        'off' { $r = Invoke-GuestCode 'verifier.exe /reset' 60; $script:Hint = 'Takes effect after reboot (lab restart)'; return $r }
        'query' { return Invoke-GuestCode 'verifier.exe /querysettings; verifier.exe /query' 60 }
        default { throw 'verifier on <x.sys> [-VerifierFlags "/flags 0x209BB"] [-Force] | off | query' }
    }
}

function Cmd-Analyze {
    $run = New-RunDir 'crash'
    $d = [ordered]@{ runDir = $run }
    if ($Arg1 -and (Test-Path $Arg1)) { $dump = (Resolve-Path $Arg1).Path; $d.dump = $dump }
    else { $p = Get-GuestDump $run -mini:$Mini -keep:$Keep; $d.dump = $p; $dump = $p.hostPath }
    $d.analysis = Invoke-DumpAnalysis $dump $run @()
    $d.analysis | ConvertTo-Json -Depth 5 | Set-Content (Join-Path $run 'summary.json') -Encoding UTF8
    $d
}

function Cmd-CrashCheck {
    $since = (Get-Date).AddMinutes(-$Minutes)
    $d = [ordered]@{ hostEvents = @(Get-HostCrashEvents $since | ForEach-Object { [ordered]@{ time = $_.time; bugcheck = $_.bugcheck; params = $_.params } }) }
    try {
        $r = Invoke-Guest -TimeoutSec 60 -ArgumentList $since -Script {
            param($since)
            $bc = Get-WinEvent -FilterHashtable @{ LogName = 'System'; Id = 1001; StartTime = $since } -ErrorAction SilentlyContinue | Where-Object { $_.Message -match 'bugcheck|0x[0-9a-f]{8}' }
            $kp = Get-WinEvent -FilterHashtable @{ LogName = 'System'; ProviderName = 'Microsoft-Windows-Kernel-Power'; Id = 41; StartTime = $since } -ErrorAction SilentlyContinue
            $dumps = @(Get-Item C:\Windows\MEMORY.DMP -ErrorAction SilentlyContinue) + @(Get-ChildItem C:\Windows\Minidump\*.dmp -ErrorAction SilentlyContinue) | Where-Object { $_ }
            [pscustomobject]@{
                bugcheckEvents = @($bc | ForEach-Object { [pscustomobject]@{ time = $_.TimeCreated.ToString('o'); msg = ($_.Message -split "`r?`n")[0] } })
                unexpectedShutdowns = @($kp | ForEach-Object { $_.TimeCreated.ToString('o') })
                dumps = @($dumps | ForEach-Object { [pscustomobject]@{ path = $_.FullName; sizeMB = [math]::Round($_.Length / 1MB, 1); time = $_.LastWriteTime.ToString('o') } })
            }
        }
        $d.guest = $r.result
    } catch { $d.guest = "unreachable: $($_.Exception.Message)" }
    $d.crashed = ($d.hostEvents.Count -gt 0) -or ($d.guest -and $d.guest.bugcheckEvents.Count -gt 0)
    if ($d.crashed) { $script:Hint = 'lab analyze to get the cause (bugcheck, module, stack).' }
    $d
}

function Cmd-Cycle {
    if (-not $Arg1) { throw 'cycle <driver.sys|.inf> [-Name n] [-Test host.ps1|host.exe] [-TestArgs "..."] [-Verifier] [-NoRevert] [-NoUnload] [-Timeout s]' }
    $drv = Resolve-HostFile $Arg1
    $n = Get-DriverName $drv
    $run = New-RunDir "cycle-$n"
    $testTimeout = if ($Timeout) { $Timeout } else { 300 }
    $steps = New-Object System.Collections.Generic.List[object]
    $res = [ordered]@{ verdict = 'pass'; driver = $n; runDir = $run; steps = $steps; crash = $null; analysis = $null; events = $null; dbgprint = $null }
    function AddStep($step, $ok, $data) { $steps.Add([ordered]@{ step = $step; ok = $ok; at = (Get-Date).ToString('HH:mm:ss'); data = $data }) }

    # 0. kd broker (DbgPrint) offset
    $kdOffset = $null
    if (Test-Path (Join-Path $Root 'Artifacts\kd\broker.json')) { $st = Invoke-Kd 'status'; if ($st.ok) { $kdOffset = $st.data.logSize } }

    # 1. Known state
    if (-not $NoRevert) { $b = Restore-Clean $Cfg.cleanSnapshot; AddStep 'revert' $true @{ snapshot = $Cfg.cleanSnapshot } }
    else { $b = Start-LabVM 300; AddStep 'start' $true $null }
    $boot0 = $b.bootTime; $t0 = Get-Date
    try { $guestT0 = [datetime](Invoke-Guest -TimeoutSec 20 -Script { (Get-Date).ToString('o') }).result } catch { $guestT0 = $t0 }

    $crashed = $false; $crashPhase = $null
    function CheckLost($r, $phase) {
        if ($r.guestLost -or $r.timedOut) {
            $c = Test-GuestCrashed $t0 $boot0 90
            if ($c.crashed) { $script:cycleCrash = $c; return $phase }
            if ($r.timedOut) { return "hang:$phase" }
        }
        return $null
    }

    # 2. Install
    $ins = Install-Driver $drv
    AddStep 'install' ($ins.exitCode -eq 0) $ins
    if ($ins.exitCode -ne 0) { $res.verdict = 'install_failed' }

    # 3. Verifier (optional) - requires a reboot
    if ($res.verdict -eq 'pass' -and $Verifier) {
        $sys = [IO.Path]::GetFileName($ins.guestPath)
        $v = Invoke-GuestCode "verifier.exe $VerifierFlags /driver $sys" 60
        Invoke-GuestCode 'Restart-Computer -Force' 30 | Out-Null
        $b = Wait-Ready 600 $boot0; $boot0 = $b.bootTime
        AddStep 'verifier' $true @{ flags = $VerifierFlags; output = $v.stdout }
    }

    # 4. Load
    if ($res.verdict -eq 'pass') {
        $st = Invoke-ScAction 'start' $n 120
        $lost = CheckLost $st 'load'
        AddStep 'load' ($st.ok -and $st.state -eq 'RUNNING') $st
        if ($lost -like 'hang:*') { $res.verdict = 'hang'; $crashPhase = 'load' }
        elseif ($lost) { $crashed = $true; $crashPhase = 'load' }
        elseif (-not $st.ok) {
            $res.verdict = 'load_failed'
            if ($Win32Hints.ContainsKey([int]$st.win32)) { $res.hint = $Win32Hints[[int]$st.win32] }
        }
    }

    # 5. Test
    if ($res.verdict -eq 'pass' -and -not $crashed -and $Test) {
        $tf = Resolve-HostFile $Test
        $gdir = "$($Cfg.guest.testDir)\run"
        $s = New-LabSession
        try {
            Invoke-Command -Session $s -ArgumentList $gdir -ScriptBlock { param($d) New-Item -ItemType Directory -Force $d | Out-Null }
            Copy-Item -ToSession $s -Path $tf -Destination $gdir -Force
        } finally { Remove-PSSession $s -ErrorAction SilentlyContinue }
        $gt = "$gdir\" + (Split-Path $tf -Leaf)
        $code = "& '$gt' $TestArgs; exit `$LASTEXITCODE"
        $tr = Invoke-GuestCode $code $testTimeout $gdir
        $lost = CheckLost $tr 'test'
        AddStep 'test' ($tr.exitCode -eq 0 -and -not $lost) ([ordered]@{ exitCode = $tr.exitCode; stdout = $tr.stdout; stderr = $tr.stderr; timedOut = $tr.timedOut })
        $tr.stdout | Set-Content (Join-Path $run 'test.stdout.txt') -Encoding UTF8
        if ($lost -like 'hang:*') { $res.verdict = 'hang'; $crashPhase = 'test' }
        elseif ($lost) { $crashed = $true; $crashPhase = 'test' }
        elseif ($tr.exitCode -ne 0) { $res.verdict = 'test_failed' }
    }

    # 6. Unload (exercises DriverUnload)
    if (-not $crashed -and $res.verdict -in 'pass', 'test_failed' -and -not $NoUnload -and $Arg1 -notlike '*.inf') {
        $un = Invoke-ScAction 'stop' $n 60
        $lost = CheckLost $un 'unload'
        AddStep 'unload' ($un.ok -or $un.win32 -eq 1052) $un
        if ($lost -like 'hang:*') { $res.verdict = 'hang'; $crashPhase = 'unload' }
        elseif ($lost) { $crashed = $true; $crashPhase = 'unload' }
    }

    # 7. Hang -> NMI -> dump
    if ($res.verdict -eq 'hang') {
        try { Save-Screenshot (Join-Path $run 'hang.png') | Out-Null } catch { }
        Debug-VM -Name $VM -InjectNonMaskableInterrupt -Force -Confirm:$false
        AddStep 'nmi' $true @{ reason = "hang during $crashPhase" }
        $c = Test-GuestCrashed $t0 $boot0 120
        $script:cycleCrash = $c; $crashed = $true
    }

    # 8. Crash: live kd analysis if attached, otherwise dump
    if ($crashed) {
        if ($res.verdict -eq 'pass') { $res.verdict = 'crashed' }
        $res.crash = [ordered]@{ phase = $crashPhase; detection = $script:cycleCrash }
        try { Save-Screenshot (Join-Path $run 'bsod.png') | Out-Null } catch { }
        if (Test-KdBrokenIn) {
            $live = Invoke-Kd 'cmd' @('--command', '!analyze -v', '--timeout', '300')
            $live.data.output | Set-Content (Join-Path $run 'kd-live-analyze.txt') -Encoding UTF8
            Invoke-Kd 'go' | Out-Null
            AddStep 'kd-live-analyze' $true @{ file = (Join-Path $run 'kd-live-analyze.txt') }
        }
        try {
            Wait-DumpAfterCrash $boot0 600 | Out-Null
            $dump = Get-GuestDump $run -keep:$Keep
            AddStep 'pull-dump' $true $dump
            $res.analysis = Invoke-DumpAnalysis $dump.hostPath $run @((Split-Path $drv -Parent))
        } catch { AddStep 'dump' $false @{ error = $_.Exception.Message } }
    }

    # 9. Collection
    try { $res.events = Get-GuestEvents $guestT0 } catch { }
    if ($null -ne $kdOffset) {
        $lg = Invoke-Kd 'log' @('--since', "$kdOffset")
        if ($lg.ok) { $lg.data.text | Set-Content (Join-Path $run 'kd-dbgprint.txt') -Encoding UTF8; $res.dbgprint = (($lg.data.text -split "`n") | Select-Object -Last 60) -join "`n" }
    }
    $res | ConvertTo-Json -Depth 8 | Set-Content (Join-Path $run 'result.json') -Encoding UTF8
    $script:Ok = ($res.verdict -eq 'pass')
    if (-not $script:Ok -and -not $script:Hint) {
        $script:Hint = switch ($res.verdict) {
            'crashed' { "BSOD during '$crashPhase': see analysis.bugcheckName / symbol / stack. Full log: analysis.fullLog" }
            'hang' { "Hang during '$crashPhase', NMI injected: see analysis (stack of the blocked thread)." }
            'load_failed' { if ($res.hint) { $res.hint } else { 'Load failed: see steps[load].win32 and events.codeIntegrity' } }
            'test_failed' { 'Test exited non-zero: see steps[test].stdout/stderr' }
            default { $null }
        }
    }
    $res
}

function Cmd-Info {
    [ordered]@{
        root = $Root; vm = $VM; guestUser = $Cfg.guest.user; guestIp = $Cfg.network.guestIp; hostIp = $Cfg.network.hostIp
        guestTestDir = $Cfg.guest.testDir; guestDriversDir = "$($Cfg.guest.testDir)\drivers\<name>"
        ArtifactsDir = (Resolve-LabPath 'Artifacts'); symbolPath = (Get-SymPath @())
        kdnet = "net:port=$($Cfg.kdnet.port),key=$($Cfg.kdnet.key)"; cleanSnapshot = $Cfg.cleanSnapshot
        manualDebugger = "`"$(Join-Path $Cfg.debuggersDir 'windbg.exe')`" -k net:port=$($Cfg.kdnet.port),key=$($Cfg.kdnet.key)"
    }
}

# =====================================================================================
# Dispatch
# =====================================================================================
$script:Ok = $true
$data = $null; $err = $null
try {
    $data = switch ($Command.ToLower()) {
        'help'      { [ordered]@{ commands = $Commands; usage = 'lab <command> [args] [-Options]  (all output is JSON)'; guide = 'AGENTS.md' } }
        'doctor'    { $r = Cmd-Doctor; $script:Ok = $r.ready; $r }
        'status'    { Cmd-Status }
        'info'      { Cmd-Info }
        'start'     { Start-LabVM $(if ($Timeout) { $Timeout } else { 300 }) }
        'stop'      { if ($Force) { Stop-VM -Name $VM -TurnOff -Force } else { Stop-VM -Name $VM -Force }; [ordered]@{ state = "$((Get-LabVM).State)" } }
        'restart'   {
            if ($Force) { Stop-VM -Name $VM -TurnOff -Force; Start-LabVM 600 }
            else { $b0 = (Get-BootInfo).bootTime; Invoke-GuestCode 'Restart-Computer -Force' 30 | Out-Null; Wait-Ready 600 $b0 }
        }
        'wait'      { Wait-Ready $(if ($Timeout) { $Timeout } else { 300 }) }
        'revert'    { Restore-Clean $Arg1 }
        'snapshot'  { if (-not $Arg1) { throw 'snapshot <name>' }; Checkpoint-VM -Name $VM -SnapshotName $Arg1; [ordered]@{ created = $Arg1 } }
        'snapshots' { @(Get-VMSnapshot -VMName $VM | ForEach-Object { [ordered]@{ name = $_.Name; created = $_.CreationTime.ToString('o'); parent = $_.ParentSnapshotName } }) }
        'snapshot-delete' { if ($Arg1 -eq $Cfg.cleanSnapshot -and -not $Force) { throw "refused: '$Arg1' is the reference checkpoint (-Force to force)" }; Remove-VMSnapshot -VMName $VM -Name $Arg1; [ordered]@{ deleted = $Arg1 } }
        'exec'      { Cmd-Exec }
        'exec-file' {
            $f = Resolve-HostFile $Arg1
            $s = New-LabSession
            try { Invoke-Command -Session $s { New-Item -ItemType Directory -Force C:\Tests\scripts | Out-Null }; Copy-Item -ToSession $s $f 'C:\Tests\scripts\' -Force } finally { Remove-PSSession $s -ErrorAction SilentlyContinue }
            $Arg1 = $null; $CodeB64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes("& 'C:\Tests\scripts\$(Split-Path $f -Leaf)' $TestArgs"))
            Cmd-Exec
        }
        'sign'      { $j = & (Join-Path $Root 'scripts\sign-driver.ps1') (Resolve-HostFile $Arg1) | Out-String; $j | ConvertFrom-Json }
        'push'      { Cmd-Push }
        'pull'      { Cmd-Pull }
        'driver'    { Cmd-Driver }
        'verifier'  { Cmd-Verifier }
        'cycle'     { Cmd-Cycle }
        'crash-check' { Cmd-CrashCheck }
        'dumps'     { (Cmd-CrashCheck).guest.dumps }
        'analyze'   { Cmd-Analyze }
        'nmi'       { Debug-VM -Name $VM -InjectNonMaskableInterrupt -Force -Confirm:$false; $script:Hint = 'Dump being written; lab analyze once the guest has rebooted'; [ordered]@{ injected = $true } }
        'events'    { Get-GuestEvents (Get-Date).AddMinutes(-$Minutes) }
        'screenshot' {
            $p = if ($Out) { $Out } else { $dir = Resolve-LabPath 'Artifacts\screens'; New-Item -ItemType Directory -Force $dir | Out-Null; Join-Path $dir ("{0:yyyyMMdd-HHmmss}.png" -f (Get-Date)) }
            Save-Screenshot $p
        }
        'kd-start'  { $r = Invoke-Kd 'start'; $script:Ok = $r.ok; if (-not $r.ok) { $err = $r.error }; $r.data }
        'kd-status' { $r = Invoke-Kd 'status'; $script:Ok = $r.ok; if (-not $r.ok) { $err = $r.error }; $r.data }
        'kd-break'  { $r = Invoke-Kd 'break' @('--timeout', "$(if ($Timeout) { $Timeout } else { 30 })"); $script:Ok = $r.ok; if (-not $r.ok) { $err = $r.error }; $r.data }
        'kd-go'     { $r = Invoke-Kd 'go'; $script:Ok = $r.ok; if (-not $r.ok) { $err = $r.error }; $r.data }
        'kd-stop'   { $r = Invoke-Kd 'stop'; $script:Ok = $r.ok; if (-not $r.ok) { $err = $r.error }; $r.data }
        'kd-log'    { $r = Invoke-Kd 'log' @('--tail', "$Tail"); $script:Ok = $r.ok; if (-not $r.ok) { $err = $r.error }; $r.data }
        'kd-cmd'    {
            if (-not $Arg1) { throw 'kd-cmd "<kd command>" [-AutoBreak] [-Timeout s]' }
            $x = @('--command', $Arg1, '--timeout', "$(if ($Timeout) { $Timeout } else { 120 })"); if ($AutoBreak) { $x += '--autobreak' }
            $r = Invoke-Kd 'cmd' $x; $script:Ok = $r.ok; if (-not $r.ok) { $err = $r.error }; $r.data
        }
        default { throw "unknown command '$Command' (lab help)" }
    }
} catch {
    $script:Ok = $false
    $err = $_.Exception.Message
    if ($err -match 'permission|autoris|Access is denied|Accès refusé|required permission') { $script:Hint = 'Hyper-V permission missing: sign out/in after setup (Hyper-V Administrators group) or start opencode from an admin terminal.' }
}

$envelope = [ordered]@{ ok = [bool]$script:Ok; command = $Command; data = $data; error = $err; hint = $script:Hint; ms = [int]((Get-Date) - $Started).TotalMilliseconds }
$envelope | ConvertTo-Json -Depth 10
if ($script:Ok) { exit 0 } else { exit 1 }
