<#
Speed study: how fast can the small duck walk, and what limits it?

  .\speed_study.ps1            all variants, about 25 minutes each at full GPU power
  .\speed_study.ps1 -Smoke     a few iterations, to check everything runs

Every variant starts from the same trained walker (-From) and is fine-tuned for the same number of iterations
with the commanded forward speed widened to -TopSpeed. Only the listed settings differ:

  speed_stock        stock servos, stock step rhythm (0.6 s per left+right cycle)
  speed_quick_steps  stock servos, quicker steps (-QuickPeriod)
  speed_fast_servo   quicker steps and a speed-geared leg servo: less torque, more speed
                     (-FastTorque / -FastSpeed; a what-if, match it to a real servo before buying)

The capability test then tries forward speeds up to 1.0 m/s (2.2 mph).
Each run folder gets its duck_params.toml and a capability.json. Progress: speed_study.log
#>
param(
    [switch]$Smoke,
    [string]$From = 'logs\rsl_rl\open_duck_mini_flat\2026-12-11_06-24-46_sensors_foot_switch_push05\model_1999.pt',
    [double]$TopSpeed = 0.6,      # [m/s] highest forward speed commanded in training (0.6 m/s = 1.3 mph)
    [double]$QuickPeriod = 0.45,  # [s] left+right step cycle for the quick-step variants
    [double]$FastTorque = 2.2,    # [N*m] speed-geared servo, all leg joints
    [double]$FastSpeed = 8.0,     # [rad/s]
    [int]$Iterations = 600,
    [int]$Robots = 4096,
    [string[]]$Only = @()
)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$uv = 'C:\isaacsim-projects\tools\uv-venv\Scripts\uv.exe'
$task = 'OpenDuckLab-Velocity-Flat-Open-Duck-Mini'
$logs = Join-Path $PSScriptRoot 'logs\rsl_rl\open_duck_mini_flat'
$studyLog = Join-Path $PSScriptRoot 'speed_study.log'
$done = Join-Path $PSScriptRoot 'speed_study.done'
$env:OMNI_KIT_ACCEPT_EULA = 'YES'   # NVIDIA Omniverse License Agreement
$inv = [cultureinfo]::InvariantCulture
function N($x) { ([double]$x).ToString($inv) }
function Write-Study($text) { "$(Get-Date -Format 'HH:mm:ss')  $text" | Tee-Object -FilePath $studyLog -Append }

# Replace one "name = value" line in a settings text, keeping its comment.
function Set-Param($toml, $name, $value) {
    $pattern = "(?m)^$name\s*=\s*(\[[^\]]*\]|[^\s#]+)"
    if ($toml -notmatch $pattern) { throw "setting '$name' not found" }
    $toml -replace $pattern, "$name = $value"
}

$start = Get-Item (Resolve-Path $From).Path
$base = Get-Content (Join-Path $start.DirectoryName 'duck_params.toml') -Raw   # settings the starting policy was trained with
$wide = Set-Param $base 'forward_speed' "[-0.1, $(N $TopSpeed)]"
$quick = Set-Param $wide 'period' (N $QuickPeriod)
$fast = Set-Param (Set-Param $quick 'torque_limit' (N $FastTorque)) 'speed_limit' (N $FastSpeed)
$variants = @(
    @{ name = 'speed_stock';       toml = $wide },
    @{ name = 'speed_quick_steps'; toml = $quick },
    @{ name = 'speed_fast_servo';  toml = $fast }
)
if ($Only) { $variants = $variants | Where-Object { $_.name -in $Only } }
if ($Smoke) { $Iterations = 6; $Robots = 256 }
$forward = '0.1,0.2,0.3,0.4,0.5,0.6,0.7,0.8,0.9,1.0'

Remove-Item $done -ErrorAction SilentlyContinue
$variantDir = Join-Path $PSScriptRoot 'variants'; New-Item -ItemType Directory -Force $variantDir | Out-Null
Write-Study "speed study started (from $($start.Directory.Name), top speed $TopSpeed m/s, $Iterations iterations, $Robots robots)"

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
        & $uv run --extra isaacsim python scripts\capability_test.py --task $task --checkpoint $checkpoint.FullName --num_envs 1024 --out $report --label $v.name --forward $forward physics=isaacsim_physx *> (Join-Path $run.FullName 'capability.log')
        if (Test-Path $report) { Write-Study "$($v.name): capability report written" } else { Write-Study "$($v.name): CAPABILITY TEST FAILED (see $($run.Name)\capability.log)" }
        if ($Smoke) { Remove-Item $run.FullName -Recurse -Force }
    } catch {
        Write-Study "$($v.name): FAILED - $($_.Exception.Message)"
    }
}
Remove-Item Env:\OPEN_DUCK_PARAMS -ErrorAction SilentlyContinue
Write-Study 'speed study finished'
Set-Content $done (Get-Date -Format s)
