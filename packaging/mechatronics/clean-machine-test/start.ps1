# Opens Windows Sandbox with the release installer and this test in it, waits, and shows the result.
$box = "$env:SystemRoot\System32\WindowsSandbox.exe"
if (-not (Test-Path $box)) {
    Write-Host 'Windows Sandbox is off. Turn it on once: open PowerShell as administrator and run'
    Write-Host '  Enable-WindowsOptionalFeature -Online -FeatureName Containers-DisposableClientVM -All'
    Write-Host 'then restart Windows and double-click this file again.'
    exit 1
}
$root = (Resolve-Path "$PSScriptRoot\..\..\..").Path
$version = (Get-Content "$root\mechatronics\VERSION" -Raw).Trim()
$setup = "$root\dist\$version"
if (-not (Test-Path "$setup\Mechatronics-Studio-Setup-$version.exe")) { Write-Host "No installer in $setup"; exit 1 }
$out = "$env:USERPROFILE\mstudio-overnight\clean-machine-$(Get-Date -Format 'yyyyMMdd-HHmm')"
$scripts = "$out-scripts"
New-Item -ItemType Directory -Force $out, $scripts | Out-Null
Copy-Item "$PSScriptRoot\test.ps1", "$PSScriptRoot\model_stand_in.py", "$PSScriptRoot\chat_check.py", "$root\crates\io\src\legacy_import\samples\old-part.sc" $scripts
function Get-Folder($from, $to, $readOnly) { "<MappedFolder><HostFolder>$([Security.SecurityElement]::Escape($from))</HostFolder><SandboxFolder>$to</SandboxFolder><ReadOnly>$readOnly</ReadOnly></MappedFolder>" }
# No network in the sandbox: the app and its checks must work without the internet.
@"
<Configuration>
<VGpu>Enable</VGpu><Networking>Disable</Networking><MemoryInMB>8192</MemoryInMB>
<MappedFolders>$(Get-Folder $setup 'C:\Test\setup' 'true')$(Get-Folder $scripts 'C:\Test\scripts' 'true')$(Get-Folder $out 'C:\Test\results' 'false')</MappedFolders>
<LogonCommand><Command>powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:\Test\scripts\test.ps1</Command></LogonCommand>
</Configuration>
"@ | Set-Content "$scripts\test.wsb" -Encoding utf8
Start-Process $box -ArgumentList "`"$scripts\test.wsb`""
Write-Host "Windows Sandbox is running the test (about 10 minutes). Results: $out"
$end = (Get-Date).AddMinutes(40)
while (-not (Test-Path "$out\finished.txt") -and (Get-Date) -lt $end) { Start-Sleep 5 }
if (Test-Path "$out\result.txt") { Get-Content "$out\result.txt" }
if (-not (Test-Path "$out\finished.txt")) { Write-Host 'The test did not finish in 40 minutes.' }
Write-Host 'You can close the sandbox window now.'
