<#
Sensor study: train the same duck with different sensor sets, then run the capability test on each.

  .\sensor_study.ps1                 full study (about an hour per variant)
  .\sensor_study.ps1 -Smoke          a few iterations per variant, to check everything runs

Each variant gets its own copy of duck_params.toml with only the [sensors] section changed. The copy is
stored in the run folder next to the checkpoints, with the capability report (capability.json).
Progress is written to sensor_study.log; sensor_study.done appears when everything has finished.
#>
param(
    [switch]$Smoke,
    [int]$Robots = 0,
    [string[]]$Only = @(),
    [double]$PushSpeed = 0,     # override [disturbances] push_speed for every variant (0 = keep the file's value)
    [string]$Suffix = ''         # added to each run name, e.g. _push05
)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$uv = 'C:\isaacsim-projects\tools\uv-venv\Scripts\uv.exe'
$task = 'OpenDuckLab-Velocity-Flat-Open-Duck-Mini'
$logs = Join-Path $PSScriptRoot 'logs\rsl_rl\open_duck_mini_flat'
$studyLog = Join-Path $PSScriptRoot 'sensor_study.log'
$done = Join-Path $PSScriptRoot 'sensor_study.done'
$env:OMNI_KIT_ACCEPT_EULA = 'YES'   # NVIDIA Omniverse License Agreement

# name, foot_contact, foot_load. No variant gets the exact body velocity; all train with the privileged critic.
$variants = @(
    @{ name = 'sensors_imu_only';     contact = 'false'; load = 'false' },
    @{ name = 'sensors_foot_switch';  contact = 'true';  load = 'false' },
    @{ name = 'sensors_foot_load';    contact = 'false'; load = 'true' }
)
if ($Only) { $variants = $variants | Where-Object { $_.name -in $Only } }

function Write-Study($text) { "$(Get-Date -Format 'HH:mm:ss')  $text" | Tee-Object -FilePath $studyLog -Append }

Remove-Item $done -ErrorAction SilentlyContinue
$base = Get-Content (Join-Path $PSScriptRoot 'duck_params.toml') -Raw
$variantDir = Join-Path $PSScriptRoot 'variants'; New-Item -ItemType Directory -Force $variantDir | Out-Null
Write-Study "sensor study started (smoke=$Smoke, robots=$Robots, push=$PushSpeed, suffix=$Suffix)"

foreach ($v in $variants) {
    try {
        $toml = $base -replace '(?m)^true_body_velocity\s*=\s*\w+', 'true_body_velocity = false' `
                      -replace '(?m)^foot_contact\s*=\s*\w+', "foot_contact = $($v.contact)" `
                      -replace '(?m)^foot_load\s*=\s*\w+', "foot_load = $($v.load)" `
                      -replace '(?m)^privileged_critic\s*=\s*\w+', 'privileged_critic = true'
        if ($PushSpeed -gt 0) { $toml = $toml -replace '(?m)^push_speed\s*=\s*[\d.]+', ('push_speed = ' + $PushSpeed.ToString([cultureinfo]::InvariantCulture)) }
        $runName = $v.name + $Suffix
        $variantToml = Join-Path $variantDir "$runName.toml"
        Set-Content $variantToml $toml -NoNewline
        $env:OPEN_DUCK_PARAMS = $variantToml

        $extra = @()
        if ($Smoke) { $extra += '--max_iterations', '6' }
        if ($Robots) { $extra += '--num_envs', $Robots } elseif ($Smoke) { $extra += '--num_envs', '256' }
        $before = @(Get-ChildItem $logs -Directory -ErrorAction SilentlyContinue).Name
        Write-Study "$($v.name): training"
        & $uv run --extra isaacsim isaaclab train --rl_library rsl_rl --task $task --run_name $runName @extra physics=isaacsim_physx *> (Join-Path $PSScriptRoot "train_$runName.log")

        $run = Get-ChildItem $logs -Directory | Where-Object { $_.Name -notin $before } | Sort-Object Name | Select-Object -Last 1
        if (-not $run) { throw "no run folder was created" }
        $checkpoint = Get-ChildItem $run.FullName -Filter 'model_*.pt' | Sort-Object { [int]($_.BaseName -replace '\D') } | Select-Object -Last 1
        if (-not $checkpoint) { throw "no checkpoint in $($run.Name)" }
        Copy-Item $variantToml (Join-Path $run.FullName 'duck_params.toml')
        Write-Study "$($v.name): trained -> $($run.Name)\$($checkpoint.Name); running capability test"

        $env:OPEN_DUCK_PARAMS = Join-Path $run.FullName 'duck_params.toml'
        $report = Join-Path $run.FullName 'capability.json'
        & $uv run --extra isaacsim python scripts\capability_test.py --task $task --checkpoint $checkpoint.FullName --num_envs 1024 --out $report --label $runName physics=isaacsim_physx *> (Join-Path $run.FullName 'capability.log')
        if (Test-Path $report) { Write-Study "$($v.name): capability report written" } else { Write-Study "$($v.name): CAPABILITY TEST FAILED (see $($run.Name)\capability.log)" }
        if ($Smoke) { Rename-Item $run.FullName "smoke_$($run.Name)" }
    } catch {
        Write-Study "$($v.name): FAILED - $($_.Exception.Message)"
    }
}
Remove-Item Env:\OPEN_DUCK_PARAMS -ErrorAction SilentlyContinue
Write-Study 'sensor study finished'
Set-Content $done (Get-Date -Format s)
