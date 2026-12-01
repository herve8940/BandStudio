# The assistant uses native Tk so it can install WebView2 before launching BandStudio.
$ErrorActionPreference = 'Stop'
$client = 'Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}'
function Test-Runtime {
    foreach ($key in @("HKLM:\Software\WOW6432Node\$client", "HKCU:\Software\$client")) {
        $version = Get-ItemPropertyValue -LiteralPath $key -Name pv -ErrorAction SilentlyContinue
        if ($version -and ([version]$version -gt [version]'0.0.0.0')) { return $true }
    }
    return $false
}
if (Test-Runtime) { exit 0 }
$directory = New-Item -Type Directory -Path (Join-Path ([IO.Path]::GetTempPath()) ([Guid]::NewGuid().ToString()))
try {
    $bootstrapper = Join-Path $directory.FullName 'MicrosoftEdgeWebview2Setup.exe'
    Invoke-WebRequest -UseBasicParsing -Uri 'https://go.microsoft.com/fwlink/p/?LinkId=2124703' -OutFile $bootstrapper
    $signature = Get-AuthenticodeSignature -FilePath $bootstrapper
    if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.GetNameInfo('SimpleName', $false) -ne 'Microsoft Corporation') {
        throw 'Invalid Microsoft WebView2 installer signature.'
    }
    $setup = Start-Process -FilePath $bootstrapper -ArgumentList '/silent','/install' -PassThru -Wait
    if ($setup.ExitCode -ne 0 -or !(Test-Runtime)) { throw 'WebView2 installation failed.' }
} finally {
    Remove-Item -LiteralPath $directory.FullName -Force -Recurse
}
