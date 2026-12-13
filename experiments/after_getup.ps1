<#
One-off chain for 2026-12-13: wait for the get-up retrain (getup_v2), finish it if it was cut short, test it,
then start the walking queue (run_queue.ps1: chains r1, r2). follow_on.ps1 waits for the queue by itself.
#>
$ErrorActionPreference = 'Continue'
Set-Location (Split-Path $PSScriptRoot -Parent)
$env:OMNI_KIT_ACCEPT_EULA = 'YES'
$logs = 'logs\rsl_rl\open_duck_mini_getup'
function Test-Busy { @(Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^(python|kit)' -and $_.CommandLine -match 'isaaclab|_test\.py' }).Count -gt 0 }
function Get-Latest { $run = Get-ChildItem $logs -Directory | Sort-Object Name | Select-Object -Last 1
    Get-ChildItem $run.FullName -Filter 'model_*.pt' | Sort-Object { [int]($_.BaseName -replace 'model_', '') } | Select-Object -Last 1 }
function Note($t) { "$(Get-Date -Format 'MM-dd HH:mm:ss')  $t" | Tee-Object -FilePath queue.log -Append }
while (Test-Busy) { Start-Sleep 30 }
$ck = Get-Latest; $n = [int]($ck.BaseName -replace 'model_', '')
if ($n -lt 7400) {
    Note "getup_v2 stopped at iteration $n; continuing to 7498"
    .\duck.ps1 train -Skill getup -Name getup_v2b -From $ck.FullName -Iterations (7498 - $n) *> experiments\logs\train_getup_v2b.log
    while (Test-Busy) { Start-Sleep 30 }
}
Note 'getup_v2: trained; testing'
.\duck.ps1 getup *> experiments\logs\getup_v2_test.log
Note ('getup_v2: ' + ((Get-Content experiments\logs\getup_v2_test.log | Where-Object { $_ -match 'stage 5' } | Select-Object -Last 1) -replace '^\[getup\] ', ''))
.\run_queue.ps1
