# User-mode test run IN THE GUEST by `lab cycle ... -Test test.ps1 -TestArgs <mode>`
# mode: ping (default) | bugcheck | nullderef      exit 0 = pass
param([string]$Mode = 'ping')
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class Klab {
    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    public static extern IntPtr CreateFile(string n, uint a, uint s, IntPtr sa, uint c, uint f, IntPtr t);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool DeviceIoControl(IntPtr h, uint code, byte[] inb, int inl, byte[] outb, int outl, out int ret, IntPtr ov);
    [DllImport("kernel32.dll")] public static extern bool CloseHandle(IntPtr h);
}
'@
function Ctl([int]$fn) { [uint32]((([int64]0x8000) -shl 16) -bor ([int64]$fn -shl 2)) }   # CTL_CODE(0x8000, fn, METHOD_BUFFERED, ANY)
$h = [Klab]::CreateFile('\\.\KLabSample', [uint32]3221225472, 0, [IntPtr]::Zero, 3, 0, [IntPtr]::Zero)
if ($h -eq [IntPtr]-1) { Write-Error "CreateFile failed: $([Runtime.InteropServices.Marshal]::GetLastWin32Error())"; exit 2 }
$code = switch ($Mode) { 'ping' { Ctl 0x800 } 'bugcheck' { Ctl 0x801 } 'nullderef' { Ctl 0x802 } default { throw "unknown mode $Mode" } }
$out = New-Object byte[] 64; $ret = 0
$ok = [Klab]::DeviceIoControl($h, $code, $null, 0, $out, $out.Length, [ref]$ret, [IntPtr]::Zero)
[Klab]::CloseHandle($h) | Out-Null
if (-not $ok) { Write-Error "DeviceIoControl failed: $([Runtime.InteropServices.Marshal]::GetLastWin32Error())"; exit 3 }
$txt = [Text.Encoding]::ASCII.GetString($out, 0, [Math]::Max(0, $ret - 1))
"driver answered: '$txt'"
if ($Mode -eq 'ping' -and $txt -ne 'pong from kernel') { exit 4 }
exit 0
