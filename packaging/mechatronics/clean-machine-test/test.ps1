# The clean-machine test: runs by itself inside Windows Sandbox (see "Run the clean-machine test.cmd").
# Installs, opens an old and a new design, saves, reopens, checks the engine and the AI team, uninstalls.
# Writes C:\Test\results\result.txt and pictures. It must never run on a real computer.
param([string]$Setup = 'C:\Test\setup', [string]$Here = 'C:\Test\scripts', [string]$Out = 'C:\Test\results')
if ($env:USERNAME -ne 'WDAGUtilityAccount') { Write-Host 'This test runs only inside Windows Sandbox.'; exit 1 }
$ErrorActionPreference = 'Continue'
$app = "$env:LOCALAPPDATA\Programs\MechatronicsStudio"
$work = "$env:USERPROFILE\Documents\Designs"
$log = "$Out\result.txt"
$script:failed = 0
Set-Content $log "Clean-machine test, $(Get-Date -Format 'yyyy-MM-dd HH:mm'), $((Get-CimInstance Win32_OperatingSystem).Caption) $([Environment]::OSVersion.Version)" -Encoding utf8

function Write-Line($text) { Write-Host $text; Add-Content $log $text -Encoding utf8 }
function Test-Step($name, [bool]$ok, $detail = '') {
    if (-not $ok) { $script:failed++ }
    Write-Line ("{0}  {1}{2}" -f $(if ($ok) { 'PASS' } else { 'FAIL' }), $name, $(if ($detail) { ": $detail" } else { '' }))
}
function Save-Picture($name) {
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing
    $b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
    $bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size)
    $bmp.Save("$Out\$name.png", [System.Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose(); $bmp.Dispose()
}
function Get-Default($key) { (Get-ItemProperty -LiteralPath "Registry::HKEY_CURRENT_USER\Software\Classes\$key" -ErrorAction SilentlyContinue).'(default)' }
function Get-Size($design) {
    $json = "$env:TEMP\size.json"; Remove-Item $json -ErrorAction SilentlyContinue
    & "$app\mstudio-cli-full.exe" eval $design --json-out $json --quiet | Out-Null
    if (Test-Path $json) { ((Get-Content $json -Raw | ConvertFrom-Json).bodies[0].bbox.max | ForEach-Object { '{0:0.###}' -f $_ }) -join ' x ' }
}
# The app runs behind a small crash watcher with no window, so look at every mstudio.exe of this copy.
function Get-App { @(Get-Process mstudio -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq "$app\mstudio.exe" }) }
function Get-Helper { @(Get-Process python, pythonw, mstudio-mcp, mstudio-cli, mstudio-cli-full -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$app\*" }) }
function Open-App($design, $picture) {
    Start-Process "$app\mstudio.exe" -ArgumentList "`"$design`""
    $name = [IO.Path]::GetFileNameWithoutExtension($design)
    $end = (Get-Date).AddSeconds(120); $win = $null
    while (-not $win -and (Get-Date) -lt $end) {
        Start-Sleep 1
        $win = Get-App | Where-Object { $_.MainWindowTitle -like "*$name*" } | Select-Object -First 1
    }
    if ($win) { [void](New-Object -ComObject WScript.Shell).AppActivate($win.Id) }
    Start-Sleep 20
    Save-Picture $picture
    $titles = (Get-App | ForEach-Object { "'$($_.MainWindowTitle)'" }) -join ' '
    if ($win) { $win.Refresh() }
    Test-Step "The app opens $([IO.Path]::GetFileName($design))" ([bool]$win -and -not $win.HasExited -and $win.Responding) "window titles $titles"
}
function Close-App {
    Get-App | Where-Object { $_.MainWindowHandle -ne 0 } | ForEach-Object { [void]$_.CloseMainWindow() }
    $end = (Get-Date).AddSeconds(20)
    while ((Get-App).Count -and (Get-Date) -lt $end) { Start-Sleep 1 }
    if ((Get-App).Count) {
        Save-Picture 'close-asked'
        Write-Line 'NOTE  the app was still open 20 s after closing it (close-asked.png); it was stopped'
        Get-App | Stop-Process -Force
        Start-Sleep 3
    }
}
# not named $App: that would hide $app, the install folder
function Test-Team($what, $expected, [switch]$WithApp) {
    $list = @('-m', 'mstudio_team', 'doctor', '--json'); if ($WithApp) { $list += '--wait-app' }
    Push-Location "$app\mechatronics\app"
    $found = & "$app\mechatronics\python\python.exe" $list | ForEach-Object { $_ | ConvertFrom-Json }
    Pop-Location
    Write-Line "      doctor, ${what}:"
    foreach ($c in $found) { Write-Line ("        {0} {1}: {2}" -f $(if ($c.ok) { 'ok ' } else { 'FIX' }), $c.what, $c.detail) }
    $wrong = @($expected.Keys | Where-Object { $id = $_; $one = $found | Where-Object { $_.id -eq $id }; (-not $one) -or $one.ok -ne $expected[$id] })
    Test-Step "Doctor, $what" ($wrong.Count -eq 0) $(if ($wrong) { "unexpected: $($wrong -join ', ')" } else { 'every check as expected' })
}
# The engine behind the Engineering panels: the app and the AI team's chat each start one, and only one may stay.
$bridge = "$env:USERPROFILE\mstudio-team\bridge"
function Test-Engine {
    $own = @(Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" | Where-Object { $_.CommandLine -like "*$app\*engine*" })
    $lock = (Get-Content "$bridge\engine.lock" -ErrorAction SilentlyContinue) -join ''
    $panels = @(Get-ChildItem "$bridge\panels\*.tsv" -ErrorAction SilentlyContinue).Count
    Test-Step 'One engine runs with the app' ($own.Count -eq 1 -and "$($own[0].ProcessId)" -eq $lock -and $panels -gt 0) "engines running: $($own.Count), engine in use: $lock, panels: $panels"
}
function Test-EngineFile {
    Remove-Item "$bridge\engine.lock" -ErrorAction SilentlyContinue
    $err = "$env:TEMP\engine-error.txt"
    $e = Start-Process "$app\mechatronics\python\pythonw.exe" -ArgumentList "`"$app\mechatronics\app\engine.pyw`"", '--no-app-refresh' -WorkingDirectory "$app\mechatronics\app" -RedirectStandardError $err -PassThru
    $end = (Get-Date).AddSeconds(30)
    while (-not (Test-Path "$bridge\engine.lock") -and -not $e.HasExited -and (Get-Date) -lt $end) { Start-Sleep -Milliseconds 200 }
    Test-Step 'The engine starts without the app' ((Test-Path "$bridge\engine.lock") -and -not $e.HasExited) ((Get-Content $err -ErrorAction SilentlyContinue | Select-Object -Last 1) -join '')
    if (-not $e.HasExited) { $e.Kill(); [void]$e.WaitForExit(5000) }
    Remove-Item "$bridge\engine.lock" -ErrorAction SilentlyContinue
}

# 1. install
$exe = Get-ChildItem "$Setup\Mechatronics-Studio-Setup-*.exe" | Select-Object -First 1
if (-not $exe) { Test-Step 'Installer found' $false $Setup; exit 1 }
$sum = (Get-FileHash $exe.FullName -Algorithm SHA256).Hash.ToLower()
$listed = Get-Content "$Setup\SHA256SUMS.txt" -ErrorAction SilentlyContinue | Where-Object { $_ -like "*$($exe.Name)" }
Test-Step 'Checksum matches SHA256SUMS.txt' ([bool]$listed -and $listed.StartsWith($sum)) $sum
Write-Line "NOTE  signature: $((Get-AuthenticodeSignature $exe.FullName).Status) (unsigned: SmartScreen warns when it was downloaded)"
$t = Get-Date
$p = Start-Process $exe.FullName -ArgumentList '/S' -PassThru -Wait
Test-Step 'Installs without questions and without administrator rights' ($p.ExitCode -eq 0 -and (Test-Path "$app\mstudio.exe")) "$([int]((Get-Date) - $t).TotalSeconds) s, into $app"
$missing = @('mstudio.exe', 'mstudio-cli.exe', 'mstudio-cli-full.exe', 'mstudio-mcp.exe', 'LICENSE.txt', 'THIRD-PARTY-LICENSES.txt', 'THIRD_PARTY_LICENSES.md', 'PYTHON-LICENSES.txt', 'mechatronics\Guide.txt', 'mechatronics\library\index.json', 'mechatronics\fasteners\catalog.json', 'mechatronics\python\python.exe') | Where-Object { -not (Test-Path "$app\$_") }
Test-Step 'Install folder is complete' (-not $missing) ($missing -join ', ')
$v = (Get-Item "$app\mstudio.exe").VersionInfo
Test-Step 'Version of the program' ($exe.Name -like "*$($v.ProductVersion).exe") $v.ProductVersion
$start = "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Mechatronics Studio.lnk"
$desk = "$([Environment]::GetFolderPath('Desktop'))\Mechatronics Studio.lnk"
Test-Step 'Start menu entry' (Test-Path $start)
Test-Step 'Desktop icon' (Test-Path $desk)
$un = Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\MechatronicsStudio' -ErrorAction SilentlyContinue
Test-Step 'Listed in Installed apps' ($un.DisplayVersion -eq $v.ProductVersion) "$($un.DisplayName) $($un.DisplayVersion)"
& "$app\mstudio-cli-full.exe" file-types register --default | Out-Null
$link = Get-Default 'mstudio\shell\open\command'
Test-Step 'mstudio:// links' ($link -eq "`"$app\mstudio.exe`" --open-url `"%1`"") $link
foreach ($ext in 'mstudio', 'sc', 'solidcraft', 'scprt', 'scasm') {
    $id = Get-Default ".$ext"; $cmd = if ($id) { Get-Default "$id\shell\open\command" }
    Test-Step "Double click on .$ext" ($cmd -like "*$app\mstudio.exe*") "$id"
}

# 2. an old and a new design
New-Item -ItemType Directory -Force $work | Out-Null
Copy-Item "$Here\old-part.sc" $work
& "$app\mstudio-cli-full.exe" run --in "$work\old-part.sc" --save "$work\new-part.mstudio" --quiet | Out-Null
Test-Step 'Old .sc design opens and is saved as .mstudio' ((Get-Size "$work\new-part.mstudio") -eq '40 x 30 x 10') (Get-Size "$work\new-part.mstudio")
& "$app\mstudio-cli-full.exe" run --in "$work\new-part.mstudio" --param 'len=55' --save "$work\changed.mstudio" --quiet | Out-Null
Test-Step 'Changed, saved and opened again' ((Get-Size "$work\changed.mstudio") -eq '55 x 30 x 10') (Get-Size "$work\changed.mstudio")

# 3. the AI team without and with a model server
Test-Team 'no LM Studio' @{ server = $false; model = $false; tools = $false; team = $true }
$server = Start-Process "$app\mechatronics\python\python.exe" -ArgumentList "`"$Here\model_stand_in.py`"" -WindowStyle Hidden -PassThru
Start-Sleep 3
# the Start menu opens by itself in a new sandbox and would cover the pictures
(New-Object -ComObject WScript.Shell).SendKeys('{ESC}')
Open-App "$work\old-part.sc" 'first-start-old-design'
Test-Engine
Test-Team 'a stand-in model server and the app running' @{ server = $true; model = $true; tools = $true; team = $true; bridge = $false } -WithApp
Save-Picture 'setup-window'
Close-App
$chat = & "$app\mechatronics\python\python.exe" "$Here\chat_check.py" "$app\mechatronics\app"
Test-Step 'The AI team answers with symbols and the answer ends' ($LASTEXITCODE -eq 0) "$(@($chat)[0])"
# "Let AI agents connect" is off until the user turns it on; this switches it on for one run
$env:MSTUDIO_CONTROL_PORT = '27878'
Open-App "$work\changed.mstudio" 'new-design'
Test-Team 'agents allowed to connect' @{ server = $true; model = $true; tools = $true; team = $true; bridge = $true } -WithApp
Close-App
Remove-Item Env:MSTUDIO_CONTROL_PORT
if (-not $server.HasExited) { $server.Kill(); [void]$server.WaitForExit(5000) }
$end = (Get-Date).AddSeconds(15)
while ((Get-Helper).Count -and (Get-Date) -lt $end) { Start-Sleep 1 }
Test-Step 'Nothing keeps running after the app is closed' (-not (Get-Helper).Count) ((Get-Helper | ForEach-Object { $_.Name }) -join ', ')
$crash = @(Get-ChildItem "$env:LOCALAPPDATA\MechatronicsStudio\crashes" -Recurse -File -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -ne '.seen' -and $_.Directory.Name -ne 'sessions' }) # sessions: the record every run keeps
Test-Step 'No crash reports' ($crash.Count -eq 0) ($crash.Name -join ', ')
$crash | Copy-Item -Destination $Out

Test-EngineFile

# 4. uninstall
Copy-Item "$work\changed.mstudio" "$app\kept-in-the-app-folder.mstudio"
# a helper still running, as when LM Studio uses the team: uninstalling must stop it
$busy = Start-Process "$app\mechatronics\python\pythonw.exe" -ArgumentList '-c', '"import time; time.sleep(600)"' -PassThru
Start-Sleep 2
$p = Start-Process "$app\Uninstall.exe" -ArgumentList '/S', "_?=$app" -PassThru -Wait
$left = @(Get-ChildItem $app -Recurse -File -ErrorAction SilentlyContinue | Where-Object { $_.Name -notin 'Uninstall.exe', 'kept-in-the-app-folder.mstudio' })
Test-Step 'Uninstall stops its own helpers' ($busy.HasExited)
Test-Step 'Uninstall removes the app files' ($p.ExitCode -eq 0 -and $left.Count -eq 0) "$($left.Count) left $(($left | Select-Object -First 3).Name -join ', ')"
Test-Step 'Uninstall keeps designs' ((Test-Path "$work\old-part.sc") -and (Test-Path "$work\changed.mstudio") -and (Test-Path "$app\kept-in-the-app-folder.mstudio"))
Test-Step 'Shortcuts are gone' (-not (Test-Path $start) -and -not (Test-Path $desk))
$keys = @('HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\MechatronicsStudio', 'HKCU:\Software\MechatronicsStudio', 'HKCU:\Software\Classes\mstudio') | Where-Object { Test-Path $_ }
Test-Step 'Registry entries are gone' (-not $keys) ($keys -join ', ')
Test-Step 'File types are released' (-not (Get-Default '.mstudio') -and -not (Get-Default '.sc'))

Write-Line $(if ($script:failed) { "`n$($script:failed) step(s) FAILED" } else { "`nEverything passed" })
Set-Content "$Out\finished.txt" $script:failed
