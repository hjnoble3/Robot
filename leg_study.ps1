<#
Leg study: does a longer leg make the small duck faster, and what does it cost the servos?

  .\leg_study.ps1            all variants, about 25 minutes each at full GPU power
  .\leg_study.ps1 -Smoke     a few iterations, to check everything runs

Build the robot variants first (once):
  .\make_robot.ps1 -Name legs100
  .\make_robot.ps1 -Name legs125 -Upper 1.25 -Lower 1.25
  .\make_robot.ps1 -Name legs150 -Upper 1.5 -Lower 1.5

Every variant starts from the same trained walker (-From, the quick-step speed policy) and is fine-tuned for
the same number of iterations with the stronger knee servo and forward speeds up to -TopSpeed. Only the
robot model differs:

  legs_100   stock leg length (the control)
  legs_125   upper and lower leg 25% longer
  legs_150   upper and lower leg 50% longer

The longer-legged robots start further from the policy they are fine-tuned from, so equal iterations favour
the stock one slightly. The capability test tries forward speeds up to 1.4 m/s (3.1 mph).
Each run folder gets its duck_params.toml and a capability.json. Progress: leg_study.log
#>
param(
    [switch]$Smoke,
    [string]$From = 'logs\rsl_rl\open_duck_mini_flat\2026-12-11_16-32-19_speed_quick_steps\model_2598.pt',
    [double]$TopSpeed = 0.9,      # [m/s] highest forward speed commanded in training (0.9 m/s = 2.0 mph)
    [double]$KneeTorque = 5.0,    # [N*m] stronger knee servo, all variants
    [double]$KneeSpeed = 8.0,     # [rad/s]
    [int]$Iterations = 600,
    [int]$Robots = 4096,
    [string[]]$Only = @()
)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$uv = 'C:\isaacsim-projects\tools\uv-venv\Scripts\uv.exe'
$task = 'OpenDuckLab-Velocity-Flat-Open-Duck-Mini'
$logs = Join-Path $PSScriptRoot 'logs\rsl_rl\open_duck_mini_flat'
$studyLog = Join-Path $PSScriptRoot 'leg_study.log'
$done = Join-Path $PSScriptRoot 'leg_study.done'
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
if ($wide -match '(?m)^\[(servo_knee|body)\]') { throw 'the starting settings already have a [servo_knee] or [body] section' }
$knee = "$wide`n[servo_knee]`ntorque_limit = $(N $KneeTorque)   # [N*m]`nspeed_limit = $(N $KneeSpeed)    # [rad/s]`n"
$variants = foreach ($legs in '100', '125', '150') {
    if (-not (Test-Path (Join-Path $PSScriptRoot "src\open_duck_lab\assets\data\gen_legs$legs\payloads"))) { throw "robot model gen_legs$legs is missing; build it with make_robot.ps1" }
    @{ name = "legs_$legs"; toml = "$knee`n[body]`nmodel = `"gen_legs$legs`"   # built by make_robot.ps1`n" }
}
if ($Only) { $variants = $variants | Where-Object { $_.name -in $Only } }
if ($Smoke) { $Iterations = 6; $Robots = 256 }
$forward = '0.2,0.4,0.6,0.7,0.8,0.9,1.0,1.1,1.2,1.4'

Remove-Item $done -ErrorAction SilentlyContinue
$variantDir = Join-Path $PSScriptRoot 'variants'; New-Item -ItemType Directory -Force $variantDir | Out-Null
Write-Study "leg study started (from $($start.Directory.Name), top speed $TopSpeed m/s, $Iterations iterations, $Robots robots)"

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
Write-Study 'leg study finished'
Set-Content $done (Get-Date -Format s)
