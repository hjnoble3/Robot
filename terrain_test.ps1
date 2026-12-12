<#
Difficult-ground test on finished runs: where does each design stop coping?

For every run it writes, in the run folder:
  terrain.json            slopes, stairs, thresholds and rough ground at normal grip
  terrain_grip_<f>.json   flat floor at reduced grip f (slippery-floor check)

    .\terrain_test.ps1                                  # the default set of runs
    .\terrain_test.ps1 -Runs legs_125                   # one run (matched on the end of the folder name)
    .\terrain_test.ps1 -Runs legs_125 -Grips @()        # terrain only, no slippery-floor check

Progress: terrain_test.log. Do not open the viewer while this runs.
#>
param(
    [string[]]$Runs = @('legs_100', 'legs_125', 'legs_150', 'femur_125', 'hips_20mm'),
    [double[]]$Grips = @(0.6, 0.4, 0.3, 0.2, 0.1)
)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$uv = 'C:\isaacsim-projects\tools\uv-venv\Scripts\uv.exe'
$task = 'OpenDuckLab-Velocity-Flat-Open-Duck-Mini'
$logs = Join-Path $PSScriptRoot 'logs\rsl_rl\open_duck_mini_flat'
$log = Join-Path $PSScriptRoot 'terrain_test.log'
$done = Join-Path $PSScriptRoot 'terrain_test.done'
$env:OMNI_KIT_ACCEPT_EULA = 'YES'   # NVIDIA Omniverse License Agreement
$inv = [cultureinfo]::InvariantCulture
function Write-Study($text) { "$(Get-Date -Format 'HH:mm:ss')  $text" | Tee-Object -FilePath $log -Append }
Remove-Item $done -ErrorAction SilentlyContinue

foreach ($name in $Runs) {
    $run = Get-ChildItem $logs -Directory | Where-Object { $_.Name -like "*_$name" } | Sort-Object Name | Select-Object -Last 1
    if (-not $run) { Write-Study "${name}: no such run"; continue }
    $ck = Get-ChildItem $run.FullName -Filter 'model_*.pt' | Sort-Object { [int]($_.BaseName -replace '\D') } | Select-Object -Last 1
    $env:OPEN_DUCK_PARAMS = Join-Path $run.FullName 'duck_params.toml'

    $report = Join-Path $run.FullName 'terrain.json'
    Remove-Item $report -ErrorAction SilentlyContinue
    & $uv run --extra isaacsim python scripts\terrain_test.py --task $task --checkpoint $ck.FullName --out $report --label $name physics=isaacsim_physx *> (Join-Path $run.FullName 'terrain.log')
    Write-Study "${name}: terrain $(if (Test-Path $report) { 'done' } else { 'FAILED (see terrain.log)' })"

    foreach ($grip in $Grips) {
        $g = $grip.ToString($inv)
        $report = Join-Path $run.FullName "terrain_grip_$g.json"
        Remove-Item $report -ErrorAction SilentlyContinue
        & $uv run --extra isaacsim python scripts\terrain_test.py --task $task --checkpoint $ck.FullName --out $report --label $name --only flat --friction $g physics=isaacsim_physx *> (Join-Path $run.FullName "terrain_grip_$g.log")
        Write-Study "${name}: grip $g $(if (Test-Path $report) { 'done' } else { 'FAILED' })"
    }
}
Write-Study 'terrain test finished'
Set-Content $done (Get-Date -Format s)
