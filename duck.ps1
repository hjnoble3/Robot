<#
.SYNOPSIS
    Train, watch and measure the Open Duck Mini policies.

    .\duck.ps1                    list the policies and the commands
    .\duck.ps1 walker             create or update the walker: train what is missing, test it, write RESULTS.md
    .\duck.ps1 walker play        watch the best walker so far

    A policy is described by a file in policies\ (its goal, training stages and requirements).
#>
param(
    [Parameter(Position = 0)][string]$Policy = 'help',   # a file name in policies\ (walker, getup), or: results, status, params
    [Parameter(Position = 1)][ValidateSet('update', 'plan', 'play', 'test', 'check', 'graphs')]
    [string]$Action = 'update',
    [int[]]$Seed,        # update / plan: these seeds instead of the ones in the policy file
    [string]$Stage,      # update / plan: only train these stage ids, e.g. s7,s6
    [string]$Run,        # play / test: a run folder name instead of the best run
    [int]$Robots         # play: robots to show (default 4). check: robots to simulate (default 64)
)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$uv = 'C:\isaacsim-projects\tools\uv-venv\Scripts\uv.exe'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$physics = 'physics=isaacsim_physx'
$env:OMNI_KIT_ACCEPT_EULA = 'YES'   # NVIDIA Omniverse License Agreement
$policies = @(Get-ChildItem (Join-Path $PSScriptRoot 'policies') -Filter '*.toml' | ForEach-Object { $_.BaseName })

function Show-Help {
    @"

  Open Duck Mini policies:  $($policies -join ', ')
  Each one is described in policies\<name>.toml: its goal, its training stages, and what each stage must achieve.

  .\duck.ps1 <policy>            create or update it: train every stage that is missing or changed, test each
                                 result, and rewrite RESULTS.md. Hours; safe to stop (Ctrl+C) and start again.
  .\duck.ps1 <policy> plan       print the stages and requirements, and what an update would train now
  .\duck.ps1 <policy> play       watch the best policy so far (4 robots, real time)
  .\duck.ps1 <policy> test       run its tests again on the best policy
  .\duck.ps1 <policy> check      3 training iterations with 64 robots: proves everything still runs (2 minutes)
  .\duck.ps1 <policy> graphs     reward curves in the browser (TensorBoard)

  .\duck.ps1 results             rebuild RESULTS.md from the saved test reports
  .\duck.ps1 status              graphics card state
  .\duck.ps1 params              open duck_params.toml (servos, rewards, physics: shared by every policy)

  Options:  -Seed 123        update / plan: use this seed (several: -Seed 1,2)
            -Stage s7,s6     update / plan: only train these stages
            -Run <folder>    play / test: that run instead of the best one
            -Robots 16       play / check: number of robots

  To change what a policy must do, edit its file in policies\ and run  .\duck.ps1 <policy>  again:
    a changed requirement re-scores the saved runs; a changed or added stage is trained.
  Do not play or open Isaac Sim while training: they compete for the graphics card.

"@ | Write-Host
}

function Show-GpuState {
    $q = & nvidia-smi --query-gpu=enforced.power.limit,power.max_limit,power.draw,memory.used,memory.total --format=csv,noheader,nounits 2>$null | Select-Object -First 1
    if (-not $q) { Write-Host 'GPU: nvidia-smi not available'; return }
    $v = $q -split ',\s*'
    Write-Host ("GPU: power cap {0:N0} of {1:N0} W, drawing {2:N0} W, memory {3} of {4} MiB" -f [double]$v[0], [double]$v[1], [double]$v[2], $v[3], $v[4])
    if ([double]$v[0] -lt 40) {   # 55 W is this laptop's normal working cap on its own charger; 30 W (dock) is the slow state
        Write-Warning 'The GPU is capped well below its normal 55 W (dock or small charger). Training works but is several times slower.'
    }
    if (Get-Process kit -ErrorAction SilentlyContinue) { Write-Warning 'Isaac Sim is open and using the GPU. Close it while training.' }
}

# The line  key = "value"  from the [policy] section of a policy file.
function Get-PolicyValue([string]$key) {
    $m = Select-String -Path (Join-Path $PSScriptRoot "policies\$Policy.toml") -Pattern "^$key\s*=\s*""(.+)""" | Select-Object -First 1
    if (-not $m) { throw "policies\$Policy.toml has no $key." }
    $m.Matches[0].Groups[1].Value
}

switch ($Policy) {
    'help'    { Show-Help; return }
    'status'  { Show-GpuState; return }
    'params'  { Start-Process notepad.exe (Join-Path $PSScriptRoot 'duck_params.toml'); return }
    'results' { & $python scripts\results.py; return }
}
if ($Policy -notin $policies) { throw "No policy named '$Policy'. Policies: $($policies -join ', '). Run .\duck.ps1 for help." }

$extra = @(); foreach ($s in $Seed) { $extra += '--seed', $s }; if ($Stage) { $extra += '--stage', $Stage }
switch ($Action) {
    'update' { Show-GpuState; & $python scripts\curriculum.py $Policy update @extra }
    'plan'   { & $python scripts\curriculum.py $Policy plan @extra }
    'test'   { Show-GpuState; $r = @(); if ($Run) { $r = '--run', $Run }; & $python scripts\curriculum.py $Policy test @r }
    'play'   {
        $r = @(); if ($Run) { $r = '--run', $Run }
        $best = @(& $python scripts\curriculum.py $Policy best @r)
        if ($LASTEXITCODE -ne 0) { return }
        $env:OPEN_DUCK_PARAMS = $best[1]   # the settings this run was trained with: the policy's inputs must match
        Write-Host "Playing $($best[0])"
        $n = if ($Robots) { $Robots } else { 4 }
        & $uv run --extra isaacsim isaaclab play --rl_library rsl_rl --task (Get-PolicyValue 'task') --checkpoint $best[0] --num_envs $n --viz kit --real-time $physics
    }
    'check'  {
        Show-GpuState
        $n = if ($Robots) { $Robots } else { 64 }
        & $uv run --extra isaacsim isaaclab train --rl_library rsl_rl --task (Get-PolicyValue 'task') --run_name check --num_envs $n --max_iterations 3 $physics
        # a check run is not a result: remove its folder
        Get-ChildItem (Join-Path $PSScriptRoot "logs\rsl_rl\$(Get-PolicyValue 'log_folder')") -Directory -Filter '*_check' | Remove-Item -Recurse -Force
    }
    'graphs' {
        Start-Process 'http://localhost:6006'
        & $uv run tensorboard --logdir (Join-Path $PSScriptRoot "logs\rsl_rl\$(Get-PolicyValue 'log_folder')") --port 6006
    }
}
