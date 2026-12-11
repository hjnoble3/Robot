<#
Knee servo study: does a stronger, faster knee servo make the duck more capable?

  .\knee_study.ps1            both variants, about 25 minutes each
  .\knee_study.ps1 -Smoke     a few iterations, to check everything runs

Both variants start from the same trained policy (-From) instead of from scratch, and train the same number
of extra iterations, so the only difference between them is the knee servo:
  knee_stock    knees use the [servo] values (Feetech STS3215)
  knee_strong   knees use -KneeTorque / -KneeSpeed
Each run folder gets its duck_params.toml and a capability.json. Progress: knee_study.log
#>
param(
    [switch]$Smoke,
    [string]$From = 'logs\rsl_rl\open_duck_mini_flat\2026-12-11_06-24-46_sensors_foot_switch_push05\model_1999.pt',
    [double]$KneeTorque = 5.0,   # [N*m]
    [double]$KneeSpeed = 8.0,    # [rad/s]
    [int]$Iterations = 600,
    [int]$Robots = 4096,
    [string[]]$Only = @()
)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$uv = 'C:\isaacsim-projects\tools\uv-venv\Scripts\uv.exe'
$task = 'OpenDuckLab-Velocity-Flat-Open-Duck-Mini'
$logs = Join-Path $PSScriptRoot 'logs\rsl_rl\open_duck_mini_flat'
$studyLog = Join-Path $PSScriptRoot 'knee_study.log'
$done = Join-Path $PSScriptRoot 'knee_study.done'
$env:OMNI_KIT_ACCEPT_EULA = 'YES'   # NVIDIA Omniverse License Agreement
$inv = [cultureinfo]::InvariantCulture

function Write-Study($text) { "$(Get-Date -Format 'HH:mm:ss')  $text" | Tee-Object -FilePath $studyLog -Append }

$start = Get-Item (Resolve-Path $From).Path
$base = Get-Content (Join-Path $start.DirectoryName 'duck_params.toml') -Raw   # the settings the starting policy was trained with
$knee = "`n[servo_knee]`ntorque_limit = $($KneeTorque.ToString($inv))`nspeed_limit = $($KneeSpeed.ToString($inv))`n"
$variants = @(
    @{ name = 'knee_stock';  toml = $base },
    @{ name = 'knee_strong'; toml = $base.TrimEnd() + "`n" + $knee }
)
if ($Only) { $variants = $variants | Where-Object { $_.name -in $Only } }
if ($Smoke) { $Iterations = 6; $Robots = 256 }

Remove-Item $done -ErrorAction SilentlyContinue
$variantDir = Join-Path $PSScriptRoot 'variants'; New-Item -ItemType Directory -Force $variantDir | Out-Null
Write-Study "knee study started (from $($start.Directory.Name), knee $KneeTorque N*m / $KneeSpeed rad/s, $Iterations iterations, $Robots robots)"

foreach ($v in $variants) {
    try {
        $variantToml = Join-Path $variantDir "$($v.name).toml"
        Set-Content $variantToml $v.toml -NoNewline
        $env:OPEN_DUCK_PARAMS = $variantToml
        $before = @(Get-ChildItem $logs -Directory).Name
        Write-Study "$($v.name): training"
        & $uv run --extra isaacsim isaaclab train --rl_library rsl_rl --task $task --run_name $v.name --checkpoint $start.FullName --num_envs $Robots --max_iterations $Iterations physics=isaacsim_physx *> (Join-Path $PSScriptRoot "train_$($v.name).log")

        $run = Get-ChildItem $logs -Directory | Where-Object { $_.Name -notin $before } | Sort-Object Name | Select-Object -Last 1
        if (-not $run) { throw "no run folder was created" }
        $checkpoint = Get-ChildItem $run.FullName -Filter 'model_*.pt' | Sort-Object { [int]($_.BaseName -replace '\D') } | Select-Object -Last 1
        if (-not $checkpoint) { throw "no checkpoint in $($run.Name)" }
        Copy-Item $variantToml (Join-Path $run.FullName 'duck_params.toml')
        Write-Study "$($v.name): trained -> $($run.Name)\$($checkpoint.Name); running capability test"

        $env:OPEN_DUCK_PARAMS = Join-Path $run.FullName 'duck_params.toml'
        $report = Join-Path $run.FullName 'capability.json'
        & $uv run --extra isaacsim python scripts\capability_test.py --task $task --checkpoint $checkpoint.FullName --num_envs 1024 --out $report --label $v.name physics=isaacsim_physx *> (Join-Path $run.FullName 'capability.log')
        if (Test-Path $report) { Write-Study "$($v.name): capability report written" } else { Write-Study "$($v.name): CAPABILITY TEST FAILED (see $($run.Name)\capability.log)" }
        if ($Smoke) { Rename-Item $run.FullName "smoke_$($run.Name)" }
    } catch {
        Write-Study "$($v.name): FAILED - $($_.Exception.Message)"
    }
}
Remove-Item Env:\OPEN_DUCK_PARAMS -ErrorAction SilentlyContinue
Write-Study 'knee study finished'
Set-Content $done (Get-Date -Format s)
