<#
Re-runs the capability test on finished runs with the push and payload trials at a brisk walk
(default 0.5 m/s) instead of 0.1 m/s. Speed-trained policies creep at a 0.1 m/s command, which made
the original payload figure a threshold artefact. Writes capability_walk.json in each run folder.

    .\payload_retest.ps1                 # every run from the leg and overnight studies
    .\payload_retest.ps1 -Only legs_125  # one run
#>
param([double]$WalkSpeed = 0.5, [string]$Only = '', [string]$Since = '2026-12-11_19')
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$uv = 'C:\isaacsim-projects\tools\uv-venv\Scripts\uv.exe'
$task = 'OpenDuckLab-Velocity-Flat-Open-Duck-Mini'
$logs = Join-Path $PSScriptRoot 'logs\rsl_rl\open_duck_mini_flat'
$log = Join-Path $PSScriptRoot 'payload_retest.log'
$env:OMNI_KIT_ACCEPT_EULA = 'YES'   # NVIDIA Omniverse License Agreement
$speed = $WalkSpeed.ToString([cultureinfo]::InvariantCulture)
Remove-Item (Join-Path $PSScriptRoot 'payload_retest.done') -ErrorAction SilentlyContinue
foreach ($run in Get-ChildItem $logs -Directory | Where-Object { $_.Name -ge $Since -and (-not $Only -or $_.Name -like "*_$Only") }) {
    $name = $run.Name.Substring(20)
    $ck = Get-ChildItem $run.FullName -Filter 'model_*.pt' | Sort-Object { [int]($_.BaseName -replace '\D') } | Select-Object -Last 1
    $env:OPEN_DUCK_PARAMS = Join-Path $run.FullName 'duck_params.toml'
    $report = Join-Path $run.FullName 'capability_walk.json'
    & $uv run --extra isaacsim python scripts\capability_test.py --task $task --checkpoint $ck.FullName --num_envs 1024 --out $report --label $name --walk-speed $speed --forward 0.5 --payloads 0,0.5,1.0,1.5,2.0,3.0,4.0 physics=isaacsim_physx *> (Join-Path $run.FullName 'capability_walk.log')
    "$(Get-Date -Format 'HH:mm:ss')  ${name}: $(if (Test-Path $report) { 'done' } else { 'FAILED' })" | Tee-Object -FilePath $log -Append
}
Set-Content (Join-Path $PSScriptRoot 'payload_retest.done') (Get-Date -Format s)
