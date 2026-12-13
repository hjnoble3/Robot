<#
.SYNOPSIS
    Follow-on studies. Waits for run_queue.ps1 to finish (queue.done), then runs three things and writes
    follow_on_report.md. Progress goes to queue.log.

    1. scratch   One training run from nothing with the final settings of the r1 chain, tested the same way.
                 Compared with r1's last accepted policy, it shows what training in stages buys.
    2. extras    Extra tests on r1's last accepted policy: payload at a brisk walk, facing the same way
                 after a shove (heading hold), and walking on slippery floors.
    3. getup2    The get-up policy again with another random seed.

    .\follow_on.ps1 -NoWait   start now instead of waiting for the queue
#>
param([switch]$NoWait, [int]$ScratchIterations = 4000)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
. (Join-Path $PSScriptRoot 'run_queue.ps1') -Library
$report = Join-Path $PSScriptRoot 'follow_on_report.md'

if (-not $NoWait) { while (-not (Test-Path (Join-Path $PSScriptRoot 'queue.done'))) { Start-Sleep 60 } }
Add-Type -Namespace Win32 -Name Power2 -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint esFlags);'
[void][Win32.Power2]::SetThreadExecutionState([uint32]"0x80000001")
Remove-Item (Join-Path $PSScriptRoot 'follow_on.done') -ErrorAction SilentlyContinue
Write-Queue '===== follow-on started ====='

$state = Get-Content $stateFile -Raw | ConvertFrom-Json -AsHashtable
$final = @($state.attempts) | Where-Object { $_.chain -eq 'r1' -and $_.verdict -in 'accepted', 'start' } | Select-Object -Last 1
if (-not $final) { throw 'No r1 policy found in queue_state.json.' }
$finalDir = Split-Path $final.toml
$lines = [System.Collections.Generic.List[string]]::new()
$lines.Add('# Follow-on studies: results'); $lines.Add('')
$lines.Add("Compared against the last accepted policy of the r1 chain: stage $($final.stage), run $($final.run). Simulation only, one run each.")
function Save-Report { Set-Content $report $lines }
function Format-Row($name, $m, $met) {
    $pct = { param($v) if ($null -eq $v) { '-' } else { '{0:0}%' -f (100 * [double]$v) } }
    "| $name | $($met -join ' ') | $(Format-Number $m.stand_pass) | $(& $pct $m.stand_shove08) | $(Format-Number $m.transition_pass) | $(& $pct $m.walk_shove08) | $(Format-Number $m.top_forward) | $(Format-Number $m.threshold) | $(Format-Number $m.rough) | $(Format-Number $m.stairs_up) / $(Format-Number $m.stairs_down) | $(Format-Number $m.slope_up) / $(Format-Number $m.slope_down) |"
}

# --- 1. from scratch with the final settings ---------------------------------------------------------------
try {
    Write-Queue "follow-on: training from scratch with the final r1 settings, $ScratchIterations iterations ($(Get-GpuNote))"
    $toml = Join-Path $PSScriptRoot 'experiments\variants\scratch_final.toml'
    Copy-Item $final.toml $toml -Force
    $run = Start-Training $walkTask $walkLogs 'scratch_final' $toml $null $ScratchIterations 42
    $lines.Add(''); $lines.Add('## 1. Staged training against one run from scratch'); $lines.Add('')
    $lines.Add('| Policy | Marks met | Stand still | Shove standing 0.8 | Start/stop/turn | Shove walking 0.8 | Top speed (m/s) | Threshold (cm) | Rough (cm) | Steps up/down (cm) | Ramp up/down (deg) |')
    $lines.Add('|---|---|---|---|---|---|---|---|---|---|---|')
    $lines.Add((Format-Row "r1 staged ($($final.stage))" $final.metrics $final.met))
    if ($run) {
        $m = Test-Policy $run.checkpoint $run.dir 'scratch_final'
        $met = @($marks.Keys | Where-Object { & $marks[$_].test $m })
        $lines.Add((Format-Row "from scratch, $ScratchIterations iterations ($($run.name))" $m $met))
        Write-Queue "follow-on: from scratch met marks: $($met -join ' ')"
    } else { $lines.Add('| from scratch | training produced no checkpoint | | | | | | | | | |') }
    $lines.Add(''); $lines.Add('The staged policy has had more training in total (about 3,200 iterations of walking before stage 1, plus every stage), so this is a comparison of recipes, not of equal budgets.')
} catch { $lines.Add("From-scratch run stopped with an error: $($_.Exception.Message)"); Write-Queue "follow-on: scratch failed - $($_.Exception.Message)" }
Save-Report

# --- 2. extra tests on the final staged policy ---------------------------------------------------------------
try {
    Write-Queue 'follow-on: extra tests on the final r1 policy'
    $env:OPEN_DUCK_PARAMS = $final.toml
    $py = @('run', '--extra', 'isaacsim', 'python'); $tail = @('--task', $walkTask, '--checkpoint', $final.checkpoint, '--label', 'r1_final')
    $o = Join-Path $finalDir 'capability_walk.json'
    [void](Invoke-Step 'payload at a brisk walk' ($py + 'scripts\capability_test.py' + $tail + @('--num_envs', '1024', '--out', $o, '--walk-speed', '0.5', '--forward', '0.5', '--payloads', '0,0.5,1.0,1.5,2.0,3.0,4.0', 'physics=isaacsim_physx')) (Join-Path $finalDir 'capability_walk.log') 25)
    $j = Read-Json $o
    $lines.Add(''); $lines.Add('## 2. Extra tests on the final staged policy'); $lines.Add('')
    $lines.Add('**Payload while walking at 0.5 m/s** (share of robots that stay up):'); $lines.Add('')
    if ($j) { foreach ($p in $j.payload) { $lines.Add("- $($p.payload) kg: $('{0:0}%' -f (100 * [double]$p.stayed_up))") } } else { $lines.Add('- test failed') }
    $o = Join-Path $finalDir 'stand_face_back.json'
    [void](Invoke-Step 'heading hold' ($py + 'scripts\stand_test.py' + $tail + @('--out', $o, '--face-back', 'physics=isaacsim_physx')) (Join-Path $finalDir 'stand_face_back.log') 25)
    $j = Read-Json $o
    $lines.Add(''); $lines.Add('**Facing the same way after a shove, with heading hold:**'); $lines.Add('')
    if ($j) { foreach ($r in ($j.rows | Where-Object { $_.kind -eq 'shove' })) { $lines.Add("- shove $($r.value) m/s: $('{0:0}%' -f (100 * [double]$r.stayed_up)) stay up, turned up to $($r.turn_peak_deg) deg, end $($r.turn_deg) deg off") } } else { $lines.Add('- test failed') }
    $lines.Add(''); $lines.Add('**Slippery floor** (flat tile, walking at 0.3 m/s for 10 s; grip 1.0 is rubber on a dry floor, 0.2 is close to a wet tile). Earlier runs of this check gave erratic distances, so read it with care:'); $lines.Add('')
    foreach ($grip in '0.2', '0.4', '0.7', '1.0') {
        $o = Join-Path $finalDir "terrain_grip_$grip.json"
        [void](Invoke-Step "grip $grip" ($py + 'scripts\terrain_test.py' + $tail + @('--out', $o, '--only', 'flat', '--friction', $grip, 'physics=isaacsim_physx')) (Join-Path $finalDir "terrain_grip_$grip.log") 20)
        $j = Read-Json $o; $row = if ($j) { $j.rows | Select-Object -First 1 }
        $lines.Add($(if ($row) { "- grip ${grip}: $('{0:0}%' -f (100 * [double]$row.walk_stayed_up)) stay up, walked $($row.walk_distance) m, drift while standing $($row.stand_drift) m" } else { "- grip ${grip}: test failed" }))
    }
} catch { $lines.Add("Extra tests stopped with an error: $($_.Exception.Message)"); Write-Queue "follow-on: extras failed - $($_.Exception.Message)" }
Save-Report

# --- 3. get-up with another seed ------------------------------------------------------------------------------
try {
    Write-Queue "follow-on: get-up with seed 7, 3000 iterations ($(Get-GpuNote))"
    $run = Start-Training $getupTask $getupLogs 'getup_seed7' (Join-Path $PSScriptRoot 'duck_params.toml') $null 3000 7
    $lines.Add(''); $lines.Add('## 3. Get-up with another random seed'); $lines.Add('')
    if ($run) {
        $env:OPEN_DUCK_PARAMS = Join-Path $run.dir 'duck_params.toml'
        $o = Join-Path $run.dir 'getup.json'
        [void](Invoke-Step 'getup_seed7 test' @('run', '--extra', 'isaacsim', 'python', 'scripts\getup_test.py', '--task', $getupTask, '--checkpoint', $run.checkpoint, '--label', 'getup_seed7', '--out', $o, 'physics=isaacsim_physx') (Join-Path $run.dir 'getup.log') 25)
        $j = Read-Json $o
        if ($j) {
            $lines.Add("Seed 7, 3000 iterations ($($run.name)): $('{0:0}%' -f (100 * [double]$j.all.standing)) standing after 8 s, median time $($j.all.time_s) s. Compare with the seed 42 rows in queue_report.md."); $lines.Add('')
            foreach ($r in $j.rows) { if ($null -ne $r.standing) { $lines.Add("- $($r.lying): $($r.robots) robots, $('{0:0}%' -f (100 * [double]$r.standing)) standing") } }
        } else { $lines.Add('The test failed.') }
    } else { $lines.Add('Training produced no checkpoint.') }
} catch { $lines.Add("Get-up run stopped with an error: $($_.Exception.Message)"); Write-Queue "follow-on: getup2 failed - $($_.Exception.Message)" }
Save-Report

try {
    if ((git config user.email) -like '*users.noreply.github.com') {
        git add follow_on_report.md queue_report.md 2>&1 | Out-Null
        git commit -q -m "Follow-on study report`n`nCo-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>" 2>&1 | Out-Null
        git push -q origin main 2>&1 | Out-Null
    }
} catch { Write-Queue "could not commit the follow-on report: $($_.Exception.Message)" }
Set-Content (Join-Path $PSScriptRoot 'follow_on.done') (Get-Date -Format s)
Write-Queue '===== follow-on finished ====='
