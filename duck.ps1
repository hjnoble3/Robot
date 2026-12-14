<#
.SYNOPSIS
    Train, watch and inspect the Open Duck Mini walking policy (Isaac Lab).
    Run  .\duck.ps1  with no arguments to see the list of commands.
#>
param(
    [Parameter(Position = 0)]
    [ValidateSet('help', 'status', 'test', 'train', 'resume', 'play', 'graphs', 'params', 'runs', 'capability', 'stand', 'terrain', 'transition', 'getup', 'plan', 'auto', 'results')]
    [string]$Command = 'help',
    [int]$Robots,        # override [training] num_robots for this run
    [int]$Iterations,    # override [training] iterations for this run
    [string]$Checkpoint, # play / capability: a specific model_*.pt file instead of the newest one
    [string]$From,       # train: start from this model_*.pt instead of from scratch (same sensors required)
    [string]$Name,       # train: a short name added to the run folder, e.g. stand_v1
    [ValidateSet('walk', 'getup')]
    [string]$Skill = 'walk', # which skill: walk (default) or getup (stand up from the floor)
    [int[]]$Seed,        # auto: train these seeds instead of the ones in the policy file
    [string]$Stages,     # auto: only these stage ids, e.g. s7,s6
    [switch]$FaceBack,   # stand: after a shove, turn back to the starting heading (heading hold outside the policy)
    [ValidateSet('light', 'full')]
    [string]$View = 'full'   # play: full = Isaac Sim window, light = simple 3D view (experimental: closed itself in testing)
)
$ErrorActionPreference = 'Stop'
$uv = 'C:\isaacsim-projects\tools\uv-venv\Scripts\uv.exe'
$task = 'OpenDuckLab-Velocity-Flat-Open-Duck-Mini'
$logs = Join-Path $PSScriptRoot 'logs\rsl_rl\open_duck_mini_flat'
if ($Command -eq 'getup') { $Skill = 'getup' }
if ($Skill -eq 'getup') { $task = 'OpenDuckLab-Getup-Open-Duck-Mini'; $logs = Join-Path $PSScriptRoot 'logs\rsl_rl\open_duck_mini_getup' }
$params = Join-Path $PSScriptRoot 'duck_params.toml'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$policy = if ($Skill -eq 'getup') { 'getup' } else { 'walker' }
Set-Location $PSScriptRoot


function Show-Help {
    @"

  Open Duck Mini policies
  -----------------------
  What each policy must do, and its training stages:  policies\walker.toml, policies\getup.toml

  .\duck.ps1 plan      print a policy's stages and requirements
  .\duck.ps1 auto      train the stages in order, test each, write RESULTS.md (hours; safe to stop and restart)
  .\duck.ps1 results   rebuild RESULTS.md from the saved test results
                       plan / auto take  -Skill getup  for the get-up policy;  auto also takes  -Seed 123  -Stages s7,s6

  By hand:
  .\duck.ps1 status    GPU state (power cap, memory) and the latest training run
  .\duck.ps1 params    open duck_params.toml - every tunable value is in that one file
  .\duck.ps1 test      5 iterations with 64 robots: checks that everything still runs
  .\duck.ps1 train     start a new training run using duck_params.toml
  .\duck.ps1 resume    continue the latest run from its last checkpoint
  .\duck.ps1 play      watch the latest checkpoint walk (4 robots, real-time, in a viewer window)
  .\duck.ps1 graphs    open TensorBoard with reward curves (http://localhost:6006)
  .\duck.ps1 runs      list training runs and their checkpoints
  .\duck.ps1 capability   measure a checkpoint: top speed, push and payload limits, servo load
  .\duck.ps1 stand        measure standing: drift, feet planted, servo effort, shoves, payload (stage 1 and 2)
  .\duck.ps1 terrain      measure difficult ground: ramps, steps, thresholds, rough blocks
  .\duck.ps1 transition   measure starts, slow walking, turns on the spot and stops (stage 3)
  .\duck.ps1 getup        measure getting up from the floor (stage 5; uses the get-up policy)

  The get-up skill is a separate policy: add  -Skill getup  to train / test / play / runs to work with it.

  Options for train / resume / test:
    -Robots 512        simulate this many robots instead of the value in duck_params.toml
    -Iterations 300    train this many iterations instead of the value in duck_params.toml

  Start training from an earlier result instead of from scratch (much quicker; sensors must match):
    .\duck.ps1 train -From logs\rsl_rl\open_duck_mini_flat\<run>\model_1999.pt -Iterations 600

  Options for play:
    -Robots 16         show this many robots (default 4; fewer = smoother)
    -View light        simple 3D viewer (experimental; it closed itself when tested on this laptop)

  Option for play / capability / stand / terrain:
    -Checkpoint logs\rsl_rl\open_duck_mini_flat\<run>\model_1999.pt    watch that file instead of the newest

  Typical loop:  edit params -> train -> graphs -> play -> adjust params -> train again
  Stop a run with Ctrl+C; checkpoints written so far are kept and 'resume' continues from them.
  Close the Isaac Sim window while training - it competes for the GPU.

"@ | Write-Host
}

function Show-GpuState {
    $q = & nvidia-smi --query-gpu=enforced.power.limit,power.max_limit,power.draw,clocks.gr,clocks.max.gr,memory.used,memory.total --format=csv,noheader,nounits 2>$null | Select-Object -First 1
    if (-not $q) { Write-Host 'GPU: nvidia-smi not available'; return }
    $v = $q -split ',\s*'
    Write-Host ("GPU: power cap {0:N0} of {1:N0} W, drawing {2:N0} W, clock {3} of {4} MHz, memory {5} of {6} MiB" -f [double]$v[0], [double]$v[1], [double]$v[2], $v[3], $v[4], $v[5], $v[6])
    if ([double]$v[0] -lt 40) {   # 55 W is this laptop's normal working cap on its own charger; 30 W (dock) is the slow state
        Write-Warning 'The GPU is capped well below its normal 55 W (dock or small charger). Training works but is several times slower.'
    }
    if (Get-Process kit -ErrorAction SilentlyContinue) { Write-Warning 'Isaac Sim is open and using the GPU. Close it while training.' }
}

function Get-Runs { if (Test-Path $logs) { Get-ChildItem $logs -Directory | Sort-Object Name } }

function Show-Runs {
    $runs = Get-Runs
    if (-not $runs) { Write-Host "No training runs yet in $logs"; return }
    foreach ($r in $runs) {
        $ck = Get-ChildItem $r.FullName -Filter 'model_*.pt' | Sort-Object { [int]($_.BaseName -replace 'model_', '') }
        $last = if ($ck) { $ck[-1].Name } else { 'no checkpoint' }
        Write-Host ("{0}   checkpoints: {1,3}   latest: {2}" -f $r.Name, @($ck).Count, $last)
    }
}

function Get-Overrides {
    $o = @()
    if ($Robots) { $o += '--num_envs', $Robots }
    if ($Iterations) { $o += '--max_iterations', $Iterations }
    $o
}

# Physics backend comes from [simulation] physics in duck_params.toml.
$physics = 'physx'
$m = Select-String -Path $params -Pattern '^\s*physics\s*=\s*"(\w+)"' | Select-Object -First 1
if ($m) { $physics = $m.Matches[0].Groups[1].Value }
if ($physics -eq 'physx') {
    $uvRun = @('run', '--extra', 'isaacsim'); $preset = 'physics=isaacsim_physx'; $viewer = 'kit'
    $env:OMNI_KIT_ACCEPT_EULA = 'YES'   # NVIDIA Omniverse License Agreement
} elseif ($physics -eq 'newton') {
    $uvRun = @('run'); $preset = 'physics=newton_mjwarp'; $viewer = 'newton'
} else { throw "duck_params.toml: physics must be ""physx"" or ""newton"", not ""$physics""." }

# The checkpoint to play or measure, and the settings it was trained with. A run folder that holds its own
# duck_params.toml (sensor-study runs do) is played with those settings, because the policy's inputs must match.
function Resolve-Checkpoint {
    if ($Checkpoint) { $file = Get-Item (Resolve-Path $Checkpoint).Path }
    else {
        $run = Get-Runs | Select-Object -Last 1
        $file = Get-ChildItem $run.FullName -Filter 'model_*.pt' | Sort-Object { [int]($_.BaseName -replace '\D') } | Select-Object -Last 1
        if (-not $file) { throw "No checkpoint yet in $($run.Name)." }
    }
    $saved = Join-Path $file.DirectoryName 'duck_params.toml'
    if (Test-Path $saved) { $env:OPEN_DUCK_PARAMS = $saved; Write-Host "Using the settings saved with this run: $saved" }
    $file
}

switch ($Command) {
    'help'   { Show-Help; Write-Host "  Physics backend (duck_params.toml): $physics`n" }
    'status' { Show-GpuState; Write-Host "Physics backend: $physics`n"; Show-Runs }
    'runs'   { Show-Runs }
    'params' { Start-Process notepad.exe $params }
    'test'   {
        Show-GpuState
        $r = if ($Robots) { $Robots } else { 64 }; $i = if ($Iterations) { $Iterations } else { 5 }
        & $uv @uvRun isaaclab train --rl_library rsl_rl --task $task --num_envs $r --max_iterations $i $preset
    }
    'train'  {
        Show-GpuState; $o = Get-Overrides
        if ($From) { $o += '--checkpoint', (Resolve-Path $From).Path; Write-Host "Starting from $From" }
        if ($Name) { $o += '--run_name', $Name }
        $before = @(Get-Runs).Name
        & $uv @uvRun isaaclab train --rl_library rsl_rl --task $task @o $preset
        # keep the settings with the run, so play and the tests use the ones it was trained with
        $new = Get-Runs | Where-Object { $_.Name -notin $before } | Select-Object -Last 1
        if ($new) { Copy-Item $(if ($env:OPEN_DUCK_PARAMS) { $env:OPEN_DUCK_PARAMS } else { $params }) (Join-Path $new.FullName 'duck_params.toml') }
    }
    'resume' {
        if (-not (Get-Runs)) { throw "Nothing to resume: no runs in $logs. Use: .\duck.ps1 train" }
        Show-GpuState; $o = Get-Overrides
        & $uv @uvRun isaaclab train --rl_library rsl_rl --task $task --checkpoint latest @o $preset
    }
    'play'   {
        if (-not (Get-Runs)) { throw "Nothing to play: no runs in $logs. Use: .\duck.ps1 train" }
        $ck = Resolve-Checkpoint
        $n = if ($Robots) { $Robots } else { 4 }
        $viz = if ($View -eq 'light') { 'newton' } else { $viewer }
        & $uv @uvRun isaaclab play --rl_library rsl_rl --task $task --checkpoint $ck.FullName --num_envs $n --viz $viz --real-time $preset
    }
    'capability' {
        if (-not (Get-Runs)) { throw "Nothing to measure: no runs in $logs. Use: .\duck.ps1 train" }
        if ($physics -ne 'physx') { throw 'The capability test currently supports physics = "physx" only.' }
        $ck = Resolve-Checkpoint
        $report = Join-Path $ck.DirectoryName 'capability.json'
        & $uv @uvRun python scripts\capability_test.py --task $task --checkpoint $ck.FullName --num_envs 1024 --out $report $preset 2>&1 |
            Where-Object { "$_" -match '\[capability\]|Traceback|Error' }
    }
    { $_ -in 'stand', 'terrain', 'transition', 'getup' } {
        if (-not (Get-Runs)) { throw "Nothing to measure: no runs in $logs. Use: .\duck.ps1 train" }
        if ($physics -ne 'physx') { throw 'This test currently supports physics = "physx" only.' }
        $ck = Resolve-Checkpoint
        $extra = @(); $reportName = $Command
        if ($FaceBack -and $Command -eq 'stand') { $extra = @('--face-back'); $reportName = 'stand_face_back' }
        $report = Join-Path $ck.DirectoryName "$reportName.json"
        & $uv @uvRun python "scripts\${Command}_test.py" --task $task --checkpoint $ck.FullName --out $report @extra $preset 2>&1 |
            Where-Object { "$_" -match "\[$Command\]|Traceback|Error" }
    }
    'plan'    { & $python scripts\curriculum.py $policy --plan }
    'results' { & $python scripts\results.py }
    'auto'    {
        Show-GpuState
        $a = @(); foreach ($s in $Seed) { $a += '--seed', $s }; if ($Stages) { $a += '--stages', $Stages }
        & $python scripts\curriculum.py $policy @a
    }
    'graphs' {
        if (-not (Get-Runs)) { throw "No runs to graph yet in $logs." }
        Start-Process 'http://localhost:6006'
        & $uv run tensorboard --logdir $logs --port 6006
    }
}
