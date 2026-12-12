<#
Overnight design study. Waits for the leg study, then runs, one after another:

  Part 1 - one change each, fine-tuned from the quick-step speed policy with the stronger knee (same recipe as
           the leg study, so the leg study's legs_100 is the control):
     femur_125    upper leg 25% longer, lower leg stock
     shin_125     lower leg 25% longer, upper leg stock
     hips_10mm    each hip 10 mm further out
     hips_20mm    each hip 20 mm further out
     steps_040    stock body, step cycle 0.40 s
     steps_035    stock body, step cycle 0.35 s
  Part 2 - more training for the three leg-study robots (legs_100/125/150), each continued from its own result,
           so the longer legs are not judged half-trained.

  .\overnight_study.ps1            run everything
  .\overnight_study.ps1 -Plan      only print what would run
  .\overnight_study.ps1 -Smoke     a few iterations of each, to check everything runs

Each run folder gets its duck_params.toml and a capability.json. Progress: overnight_study.log
#>
param(
    [switch]$Plan,
    [switch]$Smoke,
    [string]$From = 'logs\rsl_rl\open_duck_mini_flat\2026-12-11_16-32-19_speed_quick_steps\model_2598.pt',
    [double]$TopSpeed = 0.9,      # [m/s] highest forward speed commanded in training
    [double]$KneeTorque = 5.0,    # [N*m] stronger knee servo
    [double]$KneeSpeed = 8.0,     # [rad/s]
    [int]$Iterations = 600,       # part 1, per variant
    [int]$MoreIterations = 1000,  # part 2, per robot
    [int]$Robots = 4096,
    [string[]]$Only = @()
)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$uv = 'C:\isaacsim-projects\tools\uv-venv\Scripts\uv.exe'
$task = 'OpenDuckLab-Velocity-Flat-Open-Duck-Mini'
$logs = Join-Path $PSScriptRoot 'logs\rsl_rl\open_duck_mini_flat'
$studyLog = Join-Path $PSScriptRoot 'overnight_study.log'
$done = Join-Path $PSScriptRoot 'overnight_study.done'
$data = Join-Path $PSScriptRoot 'src\open_duck_lab\assets\data'
$env:OMNI_KIT_ACCEPT_EULA = 'YES'   # NVIDIA Omniverse License Agreement
$inv = [cultureinfo]::InvariantCulture
$forward = '0.2,0.4,0.6,0.7,0.8,0.9,1.0,1.1,1.2,1.4'
function N($x) { ([double]$x).ToString($inv) }
function Write-Study($text) { "$(Get-Date -Format 'HH:mm:ss')  $text" | Tee-Object -FilePath $studyLog -Append }
function Set-Param($toml, $name, $value) {
    $pattern = "(?m)^$name\s*=\s*(\[[^\]]*\]|[^\s#]+)"
    if ($toml -notmatch $pattern) { throw "setting '$name' not found" }
    $toml -replace $pattern, "$name = $value"
}
function Latest-Checkpoint($runDir) {
    Get-ChildItem $runDir -Filter 'model_*.pt' | Sort-Object { [int]($_.BaseName -replace '\D') } | Select-Object -Last 1
}

# Train one variant from a checkpoint with the given settings text, then run the capability test.
function Invoke-Variant($name, $toml, $checkpoint, $iterations) {
    try {
        $variantToml = Join-Path $variantDir "$name.toml"
        Set-Content $variantToml $toml -NoNewline
        $env:OPEN_DUCK_PARAMS = $variantToml
        $before = @(Get-ChildItem $logs -Directory).Name
        Write-Study "${name}: training ($iterations iterations from $(Split-Path (Split-Path $checkpoint) -Leaf))"
        & $uv run --extra isaacsim isaaclab train --rl_library rsl_rl --task $task --run_name $name --checkpoint $checkpoint --num_envs $Robots --max_iterations $iterations physics=isaacsim_physx *> (Join-Path $PSScriptRoot "train_$name.log")

        $run = Get-ChildItem $logs -Directory | Where-Object { $_.Name -notin $before } | Sort-Object Name | Select-Object -Last 1
        if (-not $run) { throw "no run folder was created" }
        $result = Latest-Checkpoint $run.FullName
        if (-not $result) { throw "no checkpoint in $($run.Name)" }
        Copy-Item $variantToml (Join-Path $run.FullName 'duck_params.toml')
        Write-Study "${name}: trained -> $($run.Name)\$($result.Name); running capability test"

        $env:OPEN_DUCK_PARAMS = Join-Path $run.FullName 'duck_params.toml'
        $report = Join-Path $run.FullName 'capability.json'
        & $uv run --extra isaacsim python scripts\capability_test.py --task $task --checkpoint $result.FullName --num_envs 1024 --out $report --label $name --forward $forward physics=isaacsim_physx *> (Join-Path $run.FullName 'capability.log')
        if (Test-Path $report) { Write-Study "${name}: capability report written" } else { Write-Study "${name}: CAPABILITY TEST FAILED (see $($run.Name)\capability.log)" }
        if ($Smoke) { Remove-Item $run.FullName -Recurse -Force }
    } catch {
        Write-Study "${name}: FAILED - $($_.Exception.Message)"
    }
}

$start = Get-Item (Resolve-Path $From).Path
$base = Get-Content (Join-Path $start.DirectoryName 'duck_params.toml') -Raw
$wide = Set-Param $base 'forward_speed' "[-0.1, $(N $TopSpeed)]"
if ($wide -match '(?m)^\[(servo_knee|body)\]') { throw 'the starting settings already have a [servo_knee] or [body] section' }
$knee = "$wide`n[servo_knee]`ntorque_limit = $(N $KneeTorque)   # [N*m]`nspeed_limit = $(N $KneeSpeed)    # [rad/s]`n"
function With-Model($toml, $model) { "$toml`n[body]`nmodel = `"$model`"   # built by make_robot.ps1`n" }

# name, robot model (and how to build it), settings
$part1 = @(
    @{ name = 'femur_125'; model = 'gen_femur125'; build = @{ Name = 'femur125'; Upper = 1.25 };    toml = $knee },
    @{ name = 'shin_125';  model = 'gen_shin125';  build = @{ Name = 'shin125';  Lower = 1.25 };    toml = $knee },
    @{ name = 'hips_10mm'; model = 'gen_hips10';   build = @{ Name = 'hips10';   HipWidth = 0.010 }; toml = $knee },
    @{ name = 'hips_20mm'; model = 'gen_hips20';   build = @{ Name = 'hips20';   HipWidth = 0.020 }; toml = $knee },
    @{ name = 'steps_040'; model = 'gen_legs100';  build = @{ Name = 'legs100' };                   toml = (Set-Param $knee 'period' '0.40') },
    @{ name = 'steps_035'; model = 'gen_legs100';  build = @{ Name = 'legs100' };                   toml = (Set-Param $knee 'period' '0.35') }
)
$part2 = 'legs_100', 'legs_125', 'legs_150'
if ($Only) { $part1 = @($part1 | Where-Object { $_.name -in $Only }); $part2 = @($part2 | Where-Object { "$($_)_long" -in $Only }) }
if ($Smoke) { $Iterations = 6; $MoreIterations = 6; $Robots = 256 }

if ($Plan) {
    "Part 1 ($Iterations iterations each, from $($start.Directory.Name)):"
    $part1 | ForEach-Object { "  $($_.name)  model=$($_.model)  built=$(Test-Path (Join-Path $data "$($_.model)\payloads"))" }
    "Part 2 ($MoreIterations more iterations each): $($part2 -join ', ')"
    return
}

Remove-Item $done -ErrorAction SilentlyContinue
$variantDir = Join-Path $PSScriptRoot 'variants'; New-Item -ItemType Directory -Force $variantDir | Out-Null
Write-Study 'overnight study: waiting for the leg study to finish'
while (-not (Test-Path (Join-Path $PSScriptRoot 'leg_study.done'))) { Start-Sleep 30 }
Write-Study "overnight study started ($Robots robots)"

foreach ($v in $part1) {
    try {
        if (-not (Test-Path (Join-Path $data "$($v.model)\payloads"))) {
            Write-Study "$($v.name): building robot model $($v.model)"
            $b = $v.build
            & (Join-Path $PSScriptRoot 'make_robot.ps1') @b *> (Join-Path $PSScriptRoot "build_$($v.model).log")
        }
    } catch { Write-Study "$($v.name): FAILED to build $($v.model) - $($_.Exception.Message)"; continue }
    Invoke-Variant $v.name (With-Model $v.toml $v.model) $start.FullName $Iterations
}

foreach ($legs in $part2) {
    $run = Get-ChildItem $logs -Directory -Filter "*_$legs" | Sort-Object Name | Select-Object -Last 1
    $ckpt = if ($run) { Latest-Checkpoint $run.FullName }
    if (-not $ckpt -or -not (Test-Path (Join-Path $run.FullName 'duck_params.toml'))) { Write-Study "${legs}_long: SKIPPED - no finished leg-study run found"; continue }
    Invoke-Variant "${legs}_long" (Get-Content (Join-Path $run.FullName 'duck_params.toml') -Raw) $ckpt.FullName $MoreIterations
}
Remove-Item Env:\OPEN_DUCK_PARAMS -ErrorAction SilentlyContinue
Write-Study 'overnight study finished'
Set-Content $done (Get-Date -Format s)
