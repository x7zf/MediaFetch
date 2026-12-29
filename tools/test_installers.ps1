# Run by GitHub Actions on Windows: install, update while running, self-test, quit.
$ErrorActionPreference = "Stop"
$app = "$env:LOCALAPPDATA\Programs\MediaFetch\MediaFetch.exe"
$bin = "$env:LOCALAPPDATA\Programs\MediaFetch\_internal\bin\ffmpeg.exe"

function Install($file, $extra) {
    $arguments = @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART") + $extra
    $process = Start-Process $file -ArgumentList $arguments -PassThru
    if (-not $process.WaitForExit(240000)) { throw "$file did not finish" }
    if ($process.ExitCode -ne 0) { throw "$file failed with $($process.ExitCode)" }
}

Install "dist\MediaFetch-Setup.exe" @()
if (-not (Test-Path $app)) { throw "Not installed" }
Start-Process $app -ArgumentList "--background"
Start-Sleep 15
$before = Get-Process MediaFetch

Install "dist\MediaFetch-Update-r1.exe" @("/CLOSEAPPLICATIONS", "/RELAUNCH=background")
Start-Sleep 15
$after = Get-Process MediaFetch
if ($after.Id -eq $before.Id) { throw "The app was not restarted" }
if (-not (Test-Path $bin)) { throw "The update removed FFmpeg" }

Start-Process $app -ArgumentList "--quit" -Wait
Start-Sleep 3
if (Get-Process MediaFetch -ErrorAction SilentlyContinue) { throw "The app did not quit" }

$report = "$env:RUNNER_TEMP\selftest.txt"
$test = Start-Process $app -ArgumentList "--selftest", $report -PassThru
if (-not $test.WaitForExit(180000)) { throw "Self-test hung" }
Get-Content $report
if ($test.ExitCode -ne 0) { throw "Self-test failed after the update" }
Write-Host "Install and update test passed"
