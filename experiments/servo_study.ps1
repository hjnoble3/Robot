<#
Servo study: what does the stronger knee buy, and would stronger servos everywhere buy more?

Same recipe as the `legs_100` run of leg_study.ps1 (stock body, 0.45 s steps, speeds up to 0.9 m/s, 600
iterations from speed_quick_steps), changing only the servos:

  knee_stock_fast   every servo stock (3.23 N*m, 5.24 rad/s): the control for the stronger knee
  all_strong        every servo 5.0 N*m, 8.0 rad/s: an upper bound for stronger hips and ankles

Compare with legs_100 (strong knee only). Progress: servo_study.log
#>
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$uv = 'C:\isaacsim-projects\tools\uv-venv\Scripts\uv.exe'
$task = 'OpenDuckLab-Velocity-Flat-Open-Duck-Mini'
$logs = Join-Path $PSScriptRoot 'logs\rsl_rl\open_duck_mini_flat'
$log = Join-Path $PSScriptRoot 'servo_study.log'
$env:OMNI_KIT_ACCEPT_EULA = 'YES'   # NVIDIA Omniverse License Agreement
$start = Join-Path $logs '2026-12-11_16-32-19_speed_quick_steps\model_2598.pt'
$base = Get-Content (Join-Path $logs '2026-12-11_19-38-38_legs_100\duck_params.toml') -Raw
$forward = '0.2,0.4,0.6,0.7,0.8,0.9,1.0,1.1,1.2,1.4'
function Write-Study($text) { "$(Get-Date -Format 'HH:mm:ss')  $text" | Tee-Object -FilePath $log -Append }
function Set-First($text, $pattern, $value) { ([regex]$pattern).Replace($text, $value, 1) }

# the first torque_limit / speed_limit in the file belong to [servo]; the [servo_knee] ones are on lines "= 5" / "= 8"
$stockKnee = $base -replace '(?m)^torque_limit = 5 ', 'torque_limit = 3.23 ' -replace '(?m)^speed_limit = 8 ', 'speed_limit = 5.24 '
$allStrong = Set-First (Set-First $base '(?m)^torque_limit = 3\.23' 'torque_limit = 5.0') '(?m)^speed_limit = 5\.24' 'speed_limit = 8.0'
$variants = @(@{ name = 'knee_stock_fast'; toml = $stockKnee }, @{ name = 'all_strong'; toml = $allStrong })
New-Item -ItemType Directory -Force variants | Out-Null
Remove-Item servo_study.done -ErrorAction SilentlyContinue

foreach ($v in $variants) {
    try {
        $toml = Join-Path $PSScriptRoot "variants\$($v.name).toml"
        Set-Content $toml $v.toml -NoNewline
        $env:OPEN_DUCK_PARAMS = $toml
        $before = @(Get-ChildItem $logs -Directory).Name
        Write-Study "$($v.name): training"
        & $uv run --extra isaacsim isaaclab train --rl_library rsl_rl --task $task --run_name $v.name --checkpoint $start --num_envs 4096 --max_iterations 600 physics=isaacsim_physx *> (Join-Path $PSScriptRoot "train_$($v.name).log")
        $run = Get-ChildItem $logs -Directory | Where-Object { $_.Name -notin $before } | Sort-Object Name | Select-Object -Last 1
        if (-not $run) { throw 'no run folder was created' }
        $ck = Get-ChildItem $run.FullName -Filter 'model_*.pt' | Sort-Object { [int]($_.BaseName -replace '\D') } | Select-Object -Last 1
        Copy-Item $toml (Join-Path $run.FullName 'duck_params.toml')
        $env:OPEN_DUCK_PARAMS = Join-Path $run.FullName 'duck_params.toml'
        Write-Study "$($v.name): trained -> $($run.Name)\$($ck.Name); testing"
        & $uv run --extra isaacsim python scripts\capability_test.py --task $task --checkpoint $ck.FullName --num_envs 1024 --out (Join-Path $run.FullName 'capability.json') --label $v.name --forward $forward physics=isaacsim_physx *> (Join-Path $run.FullName 'capability.log')
        & $uv run --extra isaacsim python scripts\capability_test.py --task $task --checkpoint $ck.FullName --num_envs 1024 --out (Join-Path $run.FullName 'capability_walk.json') --label $v.name --walk-speed 0.5 --forward 0.5 --payloads 0,0.5,1.0,1.5,2.0,3.0,4.0 physics=isaacsim_physx *> (Join-Path $run.FullName 'capability_walk.log')
        & $uv run --extra isaacsim python scripts\terrain_test.py --task $task --checkpoint $ck.FullName --out (Join-Path $run.FullName 'terrain.json') --label $v.name physics=isaacsim_physx *> (Join-Path $run.FullName 'terrain.log')
        Write-Study "$($v.name): done"
    } catch { Write-Study "$($v.name): FAILED - $($_.Exception.Message)" }
}
Set-Content servo_study.done (Get-Date -Format s)
