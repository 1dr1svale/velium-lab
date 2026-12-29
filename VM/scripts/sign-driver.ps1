<#
  Test-signs a .sys (no admin needed). Creates the "KLab Test Signing" certificate once
  (CurrentUser\My) and exports it to shared\klab-test.cer: `lab driver install` imports it
  into the guest (Root + TrustedPublisher) automatically.
    .\sign-driver.ps1 path\to\driver.sys
#>
param([Parameter(Mandatory)][string]$Path)
$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot -Parent
$Path = (Resolve-Path $Path).Path
$subject = 'CN=KLab Test Signing'
$cert = Get-ChildItem Cert:\CurrentUser\My -CodeSigningCert | Where-Object Subject -eq $subject | Select-Object -First 1
if (-not $cert) {
    $cert = New-SelfSignedCertificate -Type CodeSigningCert -Subject $subject -CertStoreLocation Cert:\CurrentUser\My `
        -KeyAlgorithm RSA -KeyLength 2048 -HashAlgorithm SHA256 -NotAfter (Get-Date).AddYears(10)
}
$cer = Join-Path $Root 'shared\klab-test.cer'
New-Item -ItemType Directory -Force (Split-Path $cer) | Out-Null
Export-Certificate -Cert $cert -FilePath $cer -Force | Out-Null

$signtool = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\*\x64\signtool.exe" -ErrorAction SilentlyContinue |
    Sort-Object FullName -Descending | Select-Object -First 1
if (-not $signtool) { throw 'signtool.exe not found (Windows SDK)' }
$o = & $signtool.FullName sign /fd SHA256 /sha1 $cert.Thumbprint /s My $Path 2>&1
if ($LASTEXITCODE) { throw "signtool: $o" }
[ordered]@{ signed = $Path; thumbprint = $cert.Thumbprint; cer = $cer } | ConvertTo-Json
