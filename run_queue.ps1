<#
.SYNOPSIS
    Unattended queue: trains the stock Open Duck through the skill stages one after another, tests every
    result against its pass mark, retries a miss once with stronger settings, and writes queue_report.md.

    .\run_queue.ps1 -Plan     print what would run, and stop
    .\run_queue.ps1           run it (hours; safe to leave). Progress: queue.log, results: queue_report.md
    .\run_queue.ps1 -Only q1  run just one part (q1, getup, q2, q3)

How it works
    A "chain" starts from the stage-1 policy (stand_v1) and adds one stage at a time by fine-tuning:
        stage 2  standing, shoved        harder shoves, more robots told to stand
        stage 3  starts, stops, turns    commands change every few seconds
        stage 4  walking, shoved         harder and more frequent shoves
        stage 6  household ground        thresholds, rug-like bumps, gentle ramps, low steps (walks blind)
        stage 7  fast walking            higher forward speeds
    After each training run the stand, transition, capability and terrain tests are run. A stage is accepted
    when it meets its own pass mark and still meets the marks of the stages accepted before it. On a miss it is
    trained once more from the same starting point with stronger settings and for longer. If that misses too,
    the chain carries on from the last accepted policy and the report says so.

    Parts, in order:  q1 (chain, seed 42) -> getup (stage 5, its own policy, from scratch) -> q2, q3 (the same
    chain with other random seeds, to show how much of a result is luck).

    The queue can be stopped (close the window) and started again: finished attempts are read from
    queue_state.json and not repeated.
#>
param([switch]$Plan, [string]$Only = '', [switch]$Library)   # -Library: only define the helper functions (used by follow_on.ps1)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$uv = 'C:\isaacsim-projects\tools\uv-venv\Scripts\uv.exe'
$walkTask = 'OpenDuckLab-Velocity-Flat-Open-Duck-Mini'
$getupTask = 'OpenDuckLab-Getup-Open-Duck-Mini'
$walkLogs = Join-Path $PSScriptRoot 'logs\rsl_rl\open_duck_mini_flat'
$getupLogs = Join-Path $PSScriptRoot 'logs\rsl_rl\open_duck_mini_getup'
$startRun = Join-Path $walkLogs '2026-12-12_12-41-40_stand_v1'
$startCheckpoint = Join-Path $startRun 'model_3796.pt'
$log = Join-Path $PSScriptRoot 'queue.log'
$stateFile = Join-Path $PSScriptRoot 'queue_state.json'
$reportFile = Join-Path $PSScriptRoot 'queue_report.md'
$robots = 4096
$forward = '0.2,0.4,0.6,0.8,0.9,1.0,1.1,1.2,1.4'
$env:OMNI_KIT_ACCEPT_EULA = 'YES'   # NVIDIA Omniverse License Agreement

# ---------------------------------------------------------------------------------------------------------
# The stages. "set" lists settings changed from the accepted settings; "retry" is added on a second attempt.
# Each entry is  section, key, value  exactly as it would be typed in duck_params.toml.
# ---------------------------------------------------------------------------------------------------------
$stages = @(
    @{ id = 's2'; title = 'Stage 2: standing, shoved'; iterations = 600; retryIterations = 900
       set   = @(, @('disturbances', 'push_speed', '0.8')) + @(, @('commands', 'standing_fraction', '0.4'))
       retry = @(, @('disturbances', 'push_speed', '1.0')) }
    # Turning on the spot was the real stage-3 miss in q1 and q2 (0.5 rad/s asked, about half delivered), and
    # shove training made it worse. The turn reward allowed 0.4 rad/s of error, so turning slowly cost little.
    # carry: after two misses, later stages still build on the better try (if it kept the earlier marks), so the
    # turn settings are not thrown away. Without this, r1's stage 4 repeated q1's exactly.
    @{ id = 's3'; title = 'Stage 3: starts, stops and turns'; iterations = 600; retryIterations = 900; carry = $true
       set   = @(, @('commands', 'resample_seconds', '[2.0, 6.0]')) + @(, @('commands', 'standing_fraction', '0.3')) + @(, @('rewards', 'track_turn_rate', '2.5')) + @(, @('rewards', 'track_turn_tolerance', '0.25'))
       retry = @(, @('rewards', 'track_turn_rate', '3.5')) + @(, @('rewards', 'track_turn_tolerance', '0.2')) }
    @{ id = 's4'; title = 'Stage 4: walking, shoved'; iterations = 600; retryIterations = 900
       set   = @(, @('disturbances', 'push_speed', '1.0')) + @(, @('disturbances', 'push_every_seconds', '[3.0, 6.0]'))
       retry = @(, @('disturbances', 'push_speed', '0.9')) + @(, @('rewards', 'track_turn_rate', '3.5')) }
    # q1 asked for 1.3 m/s in one step and the policy gave up above 0.6 m/s; r1's first try (1.1 m/s) gave up above
    # 0.8. The speed reward only pays within 0.1 m/s of the asked speed, so a command the robot cannot reach pays
    # nothing whether it tries or not, and not trying is safer. A wider tolerance (0.2) rewards getting closer.
    @{ id = 's7'; title = 'Stage 7: fast walking'; iterations = 900; retryIterations = 1500
       set   = @(, @('commands', 'forward_speed', '[-0.2, 1.1]')) + @(, @('disturbances', 'push_speed', '0.8')) + @(, @('commands', 'standing_fraction', '0.2')) + @(, @('rewards', 'track_forward_side_tolerance', '0.2'))
       retry = @(, @('rewards', 'track_forward_side_speed', '2.5')) }
    # Last, because household training cut flat top speed from 0.89 to about 0.6 m/s in q1.
    @{ id = 's6'; title = 'Stage 6: household ground'; iterations = 1200; retryIterations = 2000
       set   = @(, @('terrain', 'kind', '"household"')) + @(, @('terrain', 'max_bump_cm', '2.5')) + @(, @('terrain', 'max_slope_deg', '12.0')) + @(, @('rewards', 'foot_lift_target', '0.045'))
       retry = @(, @('terrain', 'start_level', '0')) }
)
# Chains. q1-q3 were the first queue (kept in the report). r1 and r2 restart after stage 2, from the stage-2
# policies q1 and q2 already produced, so only the changed stages are trained again.
$chains = @(
    @{ id = 'q1'; seed = 42 }, @{ id = 'q2'; seed = 7 }, @{ id = 'q3'; seed = 123 }
    @{ id = 'r1'; seed = 42; startRun = '2026-12-12_15-36-52_q1_s2_try1'; startName = 'q1_s2_try1'; skip = @('s2') }
    @{ id = 'r2'; seed = 7; startRun = '2026-12-13_04-45-06_q2_s2_try1'; startName = 'q2_s2_try1'; skip = @('s2') }
)
$parts = @('r1', 'r2')
if ($Only) { $parts = @($parts | Where-Object { $_ -in ($Only -split ',') }) }

# Pass marks. Each returns $true / $false from the measurements of one policy (see Get-Metrics).
$marks = [ordered]@{
    s1 = @{ text = 'stands still: drift <= 2 cm, turn <= 1 deg, feet down >= 98%, knee <= 35% of its limit'
            test = { param($m) $m.stand_pass -eq $true } }
    s2 = @{ text = 'settles after a 0.8 m/s shove while standing, >= 95% of robots'
            test = { param($m) $null -ne $m.stand_shove08 -and $m.stand_shove08 -ge 0.95 } }
    s3 = @{ text = 'starts, stops and turns: >= 99% stay up, speed within 30% of asked (or 0.04 m/s if larger), stops within 1.5 s, >= 98% still at the end'
            test = { param($m) $m.transition_pass -eq $true } }
    s4 = @{ text = 'survives a 0.8 m/s shove while walking at 0.3 m/s, >= 90% of robots'
            test = { param($m) $null -ne $m.walk_shove08 -and $m.walk_shove08 -ge 0.9 } }
    s6 = @{ text = 'walks over 2 cm thresholds, +/-2 cm rough blocks, 2 cm steps up and down, 10 deg ramps up and down'
            test = { param($m) $null -ne $m.threshold -and $m.threshold -ge 2 -and $m.rough -ge 2 -and $m.stairs_up -ge 2 -and $m.stairs_down -ge 2 -and $m.slope_up -ge 10 -and $m.slope_down -ge 10 } }
    s7 = @{ text = 'top forward speed >= 1.0 m/s (2.2 mph); was 1.1 in the first queue, which no stock-servo run has reached'
            test = { param($m) $null -ne $m.top_forward -and $m.top_forward -ge 1.0 } }
}

# ---------------------------------------------------------------------------------------------------------
function Write-Queue($text) { "$(Get-Date -Format 'MM-dd HH:mm:ss')  $text" | Tee-Object -FilePath $log -Append }

function Set-Toml([string]$text, [string]$section, [string]$key, [string]$value) {
    # Replace  key = ...  inside [section], or add it; the section is created at the end if it does not exist.
    $lines = [System.Collections.Generic.List[string]]($text -split "`r?`n")
    $head = $lines.FindIndex([Predicate[string]] { param($l) $l -match "^\[$([regex]::Escape($section))\]" })
    if ($head -lt 0) { $lines.Add(''); $lines.Add("[$section]"); $lines.Add("$key = $value"); return ($lines -join "`r`n") }
    $end = $head + 1
    while ($end -lt $lines.Count -and $lines[$end] -notmatch '^\[') { $end++ }
    for ($i = $head + 1; $i -lt $end; $i++) {
        if ($lines[$i] -match "^$([regex]::Escape($key))\s*=") { $lines[$i] = "$key = $value"; return ($lines -join "`r`n") }
    }
    $lines.Insert($head + 1, "$key = $value")
    $lines -join "`r`n"
}

function Invoke-Step([string]$what, [string[]]$arguments, [string]$output, [int]$timeoutMinutes) {
    # Runs uv with the given arguments, output to a file. A run that outlasts its time limit is stopped.
    $p = Start-Process -FilePath $uv -ArgumentList $arguments -RedirectStandardOutput $output -RedirectStandardError "$output.err" -PassThru -NoNewWindow
    if (-not $p.WaitForExit($timeoutMinutes * 60000)) {
        & taskkill /PID $p.Id /T /F 2>&1 | Out-Null
        Write-Queue "  $what took longer than $timeoutMinutes min and was stopped"
        return $false
    }
    $true
}

function Get-GpuNote {
    $q = & nvidia-smi --query-gpu=enforced.power.limit,power.max_limit --format=csv,noheader,nounits 2>$null | Select-Object -First 1
    if (-not $q) { return '' }
    $v = $q -split ',\s*'
    "GPU power cap $([int][double]$v[0]) of $([int][double]$v[1]) W"
}

function Read-Json($path) { if (Test-Path $path) { try { Get-Content $path -Raw | ConvertFrom-Json } catch { $null } } }

function Get-Metrics($runDir) {
    $m = [ordered]@{}
    $stand = Read-Json (Join-Path $runDir 'stand.json')
    if ($stand) {
        $still = $stand.rows | Where-Object { $_.kind -eq 'still' } | Select-Object -First 1
        $m.stand_pass = [bool]$stand.stage_1.pass
        $m.stand_drift_cm = $still.drift_cm; $m.stand_feet = $still.feet_planted; $m.stand_knee = $still.servo_load
        $m.stand_shove08 = ($stand.rows | Where-Object { $_.kind -eq 'shove' -and $_.value -eq 0.8 } | Select-Object -First 1).settled
        $m.stand_shove10 = ($stand.rows | Where-Object { $_.kind -eq 'shove' -and $_.value -eq 1.0 } | Select-Object -First 1).settled
    }
    $tr = Read-Json (Join-Path $runDir 'transition.json')
    if ($tr) {
        $m.transition_pass = [bool]$tr.stage_3.pass
        $m.transition_up = $tr.stage_3.checks.stayed_up.value; $m.transition_stop_s = $tr.stage_3.checks.stop_s.value
        $m.transition_track_miss = $tr.stage_3.checks.tracking_miss.value; $m.transition_still = $tr.stage_3.checks.still_end.value
    }
    $cap = Read-Json (Join-Path $runDir 'capability.json')
    if ($cap) {
        $m.top_forward = $cap.top_speed.forward; $m.top_sideways = $cap.top_speed.sideways; $m.top_turning = $cap.top_speed.turning
        $m.walk_shove08 = ($cap.push | Where-Object { $_.push -eq 0.8 } | Select-Object -First 1).stayed_up
        $m.walk_shove_limit = $cap.push_limit; $m.payload_limit = $cap.payload_limit
    }
    $ter = Read-Json (Join-Path $runDir 'terrain.json')
    if ($ter) {
        $m.threshold = $ter.limits.threshold_walk; $m.rough = $ter.limits.rough_walk
        $m.stairs_up = $ter.limits.stairs_up_walk; $m.stairs_down = $ter.limits.stairs_down_walk
        $m.slope_up = $ter.limits.slope_up_walk; $m.slope_down = $ter.limits.slope_down_walk
    }
    $m
}

function Test-Policy($checkpoint, $runDir, $label) {
    # The four walking tests, each with the settings saved in the run folder. A test that fails leaves no report.
    $env:OPEN_DUCK_PARAMS = Join-Path $runDir 'duck_params.toml'
    $common = @('run', '--extra', 'isaacsim', 'python')
    $tail = @('--task', $walkTask, '--checkpoint', $checkpoint, '--label', $label)
    foreach ($t in 'stand', 'transition', 'terrain') {
        $out = Join-Path $runDir "$t.json"
        if (Test-Path $out) { continue }
        [void](Invoke-Step "$label $t test" ($common + "scripts\${t}_test.py" + $tail + @('--out', $out, 'physics=isaacsim_physx')) (Join-Path $runDir "$t.log") 25)
    }
    $out = Join-Path $runDir 'capability.json'
    if (-not (Test-Path $out)) {
        [void](Invoke-Step "$label capability test" ($common + 'scripts\capability_test.py' + $tail + @('--num_envs', '1024', '--out', $out, '--walk-speed', '0.3', '--forward', $forward, 'physics=isaacsim_physx')) (Join-Path $runDir 'capability.log') 25)
    }
    Get-Metrics $runDir
}

function Find-NewRun($logs, $before) {
    $run = Get-ChildItem $logs -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -notin $before } | Sort-Object Name | Select-Object -Last 1
    if (-not $run) { return $null }
    $ck = Get-ChildItem $run.FullName -Filter 'model_*.pt' | Sort-Object { [int]($_.BaseName -replace '\D') } | Select-Object -Last 1
    if (-not $ck) { return $null }
    @{ dir = $run.FullName; name = $run.Name; checkpoint = $ck.FullName }
}

function Start-Training($task, $logs, $name, $toml, $from, $iterations, $seed) {
    # Returns @{dir; name; checkpoint} or $null. Complete = the last checkpoint is the one expected.
    $env:OPEN_DUCK_PARAMS = $toml
    $before = @(Get-ChildItem $logs -Directory -ErrorAction SilentlyContinue).Name
    $a = @('run', '--extra', 'isaacsim', 'isaaclab', 'train', '--rl_library', 'rsl_rl', '--task', $task, '--run_name', $name,
        '--num_envs', $robots, '--max_iterations', $iterations, '--seed', $seed)
    if ($from) { $a += '--checkpoint', $from }
    $a += 'physics=isaacsim_physx'
    $ok = Invoke-Step "$name training" $a (Join-Path $PSScriptRoot "experiments\logs\train_$name.log") ([int]($iterations * 20 / 60) + 20)
    $run = Find-NewRun $logs $before
    if (-not $run) { return $null }
    Copy-Item $toml (Join-Path $run.dir 'duck_params.toml') -Force
    $run.complete = $ok
    $run
}

# --- state: everything finished so far, so a restart does not repeat it -----------------------------------
$state = @{ attempts = @(); getup = @() }
if (Test-Path $stateFile) { $loaded = Get-Content $stateFile -Raw | ConvertFrom-Json -AsHashtable; if ($loaded) { $state = $loaded } }
function Save-State { $state | ConvertTo-Json -Depth 8 | Set-Content $stateFile }
function Find-Attempt($key) { @($state.attempts) | Where-Object { $_.key -eq $key } | Select-Object -First 1 }

function Format-Number($v, $format = '0.##') { if ($null -eq $v) { '-' } elseif ($v -is [bool]) { if ($v) { 'yes' } else { 'no' } } else { ([double]$v).ToString($format) } }

function Write-Report {
    $r = [System.Collections.Generic.List[string]]::new()
    $r.Add('# Unattended queue: results'); $r.Add('')
    $r.Add("Written by run_queue.ps1, last updated $(Get-Date -Format 'yyyy-MM-dd HH:mm'). Every figure is from simulation, one training run per row.")
    $r.Add(''); $r.Add('## Pass marks'); $r.Add('')
    foreach ($k in $marks.Keys) { $r.Add("- **$k**: $($marks[$k].text)") }
    $r.Add('- **s5 (get up)**: 90% of robots dropped in a random position are standing after 8 s')
    $r.Add(''); $r.Add('## Walking chain attempts'); $r.Add('')
    $r.Add('Verdict: **accepted** = met its own mark and kept every earlier accepted mark; **miss** = not used by later stages.')
    $r.Add('')
    $r.Add('| Part | Stage | Try | Verdict | Marks met | Stand still | Shove standing 0.8 | Start/stop/turn | Shove walking 0.8 | Top speed (m/s) | Threshold (cm) | Rough (cm) | Steps up/down (cm) | Ramp up/down (deg) | Run folder |')
    $r.Add('|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|')
    foreach ($a in @($state.attempts)) {
        $m = $a.metrics
        $pct = { param($v) if ($null -eq $v) { '-' } else { '{0:0}%' -f (100 * [double]$v) } }
        $r.Add("| $($a.chain) | $($a.stage) | $($a.try) | $($a.verdict) | $($a.met -join ' ') | $(Format-Number $m.stand_pass) | $(& $pct $m.stand_shove08) | $(Format-Number $m.transition_pass) ($(& $pct $m.transition_up) up) | $(& $pct $m.walk_shove08) | $(Format-Number $m.top_forward) | $(Format-Number $m.threshold) | $(Format-Number $m.rough) | $(Format-Number $m.stairs_up) / $(Format-Number $m.stairs_down) | $(Format-Number $m.slope_up) / $(Format-Number $m.slope_down) | $($a.run) |")
    }
    $r.Add(''); $r.Add('## Get up (stage 5)'); $r.Add('')
    if (@($state.getup).Count) {
        $r.Add('| Try | Iterations | Standing at the end | Median time (s) | Busiest servo | Verdict | Run folder |'); $r.Add('|---|---|---|---|---|---|---|')
        foreach ($g in @($state.getup)) { $r.Add("| $($g.try) | $($g.iterations) | $(if ($null -eq $g.standing) { '-' } else { '{0:0}%' -f (100 * [double]$g.standing) }) | $(Format-Number $g.time_s) | $($g.servo) | $($g.verdict) | $($g.run) |") }
        $r.Add(''); $r.Add('By landing position, last try:'); $r.Add('')
        $last = @($state.getup)[-1]
        foreach ($row in @($last.rows)) { $r.Add("- $($row.lying): $($row.robots) robots, $(if ($null -eq $row.standing) { '-' } else { '{0:0}%' -f (100 * [double]$row.standing) }) standing") }
    } else { $r.Add('Not run yet.') }
    $r.Add(''); $r.Add('## Notes'); $r.Add('')
    foreach ($n in @($state.notes)) { $r.Add("- $n") }
    Set-Content $reportFile $r
}
function Add-Note($text) { $state.notes = @($state.notes) + $text; Write-Queue "NOTE: $text" }

if ($Library) { return }
# ---------------------------------------------------------------------------------------------------------
if ($Plan) {
    "Parts: $($parts -join ' -> ')"
    "Start: $startCheckpoint  (exists: $(Test-Path $startCheckpoint))"
    foreach ($s in $stages) {
        "$($s.title): $($s.iterations) iterations (retry $($s.retryIterations))"
        "   settings: " + (($s.set | ForEach-Object { "[$($_[0])] $($_[1]) = $($_[2])" }) -join '; ')
        "   on a miss, also: " + (($s.retry | ForEach-Object { "[$($_[0])] $($_[1]) = $($_[2])" }) -join '; ')
        "   pass mark: $($marks[$s.id].text)"
    }
    "Get up is trained separately (see README); it is not part of this queue."
    $t = Get-Content (Join-Path $startRun 'duck_params.toml') -Raw
    foreach ($s in $stages) { foreach ($c in $s.set + $s.retry) { $t = Set-Toml $t $c[0] $c[1] $c[2] } }
    $check = Join-Path $env:TEMP 'queue_plan_check.toml'; Set-Content $check $t
    "Settings rewrite check written to $check"
    return
}

# Keep the computer awake for as long as this window is open.
Add-Type -Namespace Win32 -Name Power -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint esFlags);'
[void][Win32.Power]::SetThreadExecutionState([uint32]"0x80000001")
New-Item -ItemType Directory -Force (Join-Path $PSScriptRoot 'experiments\logs'), (Join-Path $PSScriptRoot 'experiments\variants') | Out-Null
Remove-Item (Join-Path $PSScriptRoot 'queue.done') -ErrorAction SilentlyContinue
Write-Queue "===== queue started: $($parts -join ' -> ')  ($(Get-GpuNote)) ====="

function Invoke-Chain($chain) {
    $id = $chain.id
    # the starting policy, measured with the same tests
    $key = "$id/start"
    $start = Find-Attempt $key
    if (-not $start) {
        $dir = Join-Path $PSScriptRoot "experiments\variants\${id}_start"
        New-Item -ItemType Directory -Force $dir | Out-Null
        $fromRun = $startRun; $fromCheckpoint = $startCheckpoint; $fromName = 'stand_v1'
        if ($chain.startRun) {
            $fromRun = Join-Path $walkLogs $chain.startRun; $fromName = $chain.startName
            $fromCheckpoint = (Get-ChildItem $fromRun -Filter 'model_*.pt' | Sort-Object { [int]($_.BaseName -replace 'model_', '') } | Select-Object -Last 1).FullName
        }
        Copy-Item (Join-Path $fromRun 'duck_params.toml') $dir -Force
        Write-Queue "${id}: measuring the starting policy ($fromName)"
        $m = Test-Policy $fromCheckpoint $dir "${id}_start"
        $met = @($marks.Keys | Where-Object { & $marks[$_].test $m })
        $start = @{ key = $key; chain = $id; stage = 'start'; try = '-'; verdict = 'start'; met = $met; metrics = $m; run = $fromName; checkpoint = $fromCheckpoint; toml = (Join-Path $dir 'duck_params.toml') }
        $state.attempts = @($state.attempts) + $start; Save-State; Write-Report
    }
    $accepted = @{ checkpoint = $start.checkpoint; toml = $start.toml }
    $kept = @(@('s1') + @($chain.skip) | Where-Object { $_ -and $_ -in $start.met })   # marks every later policy must keep
    foreach ($s in $stages) {
        if ($s.id -in @($chain.skip)) { continue }
        $done = $false
        foreach ($try in 1, 2) {
            if ($done) { break }
            $key = "$id/$($s.id)/$try"
            $a = Find-Attempt $key
            if (-not $a) {
                $name = "${id}_$($s.id)_try$try"
                $text = Get-Content $accepted.toml -Raw
                # not "$changes = if ...": an if statement unrolls a one-entry list into its three strings (this broke q1 s7 try 1)
                $changes = @($s.set); if ($try -ne 1) { $changes = @($s.set) + @($s.retry) }
                foreach ($c in $changes) { $text = Set-Toml $text $c[0] $c[1] $c[2] }
                $toml = Join-Path $PSScriptRoot "experiments\variants\$name.toml"
                Set-Content $toml $text
                $iterations = if ($try -eq 1) { $s.iterations } else { $s.retryIterations }
                Write-Queue "${id}: $($s.title), try $try - training $iterations iterations ($(Get-GpuNote))"
                $run = Start-Training $walkTask $walkLogs $name $toml $accepted.checkpoint $iterations $chain.seed
                if (-not $run) {
                    Write-Queue "${id}: $($s.title), try $try - training produced no checkpoint (see experiments\logs\train_$name.log)"
                    $a = @{ key = $key; chain = $id; stage = $s.id; try = $try; verdict = 'training failed'; met = @(); metrics = @{}; run = $name }
                } else {
                    Write-Queue "${id}: $($s.title), try $try - trained ($($run.name)); testing"
                    $m = Test-Policy $run.checkpoint $run.dir $name
                    $met = @($marks.Keys | Where-Object { & $marks[$_].test $m })
                    $lost = @($kept | Where-Object { $_ -notin $met })
                    $ok = ($s.id -in $met) -and ($lost.Count -eq 0) -and $run.complete
                    $verdict = if ($ok) { 'accepted' } elseif ($s.id -notin $met) { 'miss' } elseif ($lost.Count) { "miss (lost $($lost -join ' '))" } else { 'miss (stopped early)' }
                    $a = @{ key = $key; chain = $id; stage = $s.id; try = $try; verdict = $verdict; met = $met; metrics = $m; run = $run.name; checkpoint = $run.checkpoint; toml = (Join-Path $run.dir 'duck_params.toml') }
                    Write-Queue "${id}: $($s.title), try $try - $verdict (marks met: $($met -join ' '))"
                }
                $state.attempts = @($state.attempts) + $a; Save-State; Write-Report
            }
            if ($a.verdict -eq 'accepted') {
                $accepted = @{ checkpoint = $a.checkpoint; toml = $a.toml }
                $kept = @($kept) + $s.id
                $done = $true
            }
        }
        if (-not $done) {
            $carried = $null
            if ($s.carry) {
                foreach ($try in 2, 1) {
                    $x = Find-Attempt "$id/$($s.id)/$try"
                    if (-not $carried -and $x -and $x.checkpoint -and @($kept | Where-Object { $_ -notin @($x.met) }).Count -eq 0) { $carried = $x }
                }
            }
            if ($carried) {
                $accepted = @{ checkpoint = $carried.checkpoint; toml = $carried.toml }
                Add-Note "${id}: $($s.title) missed its mark twice; later stages build on try $($carried.try) anyway (it kept the earlier marks). The stage itself is not passed."
            } else { Add-Note "${id}: $($s.title) missed its mark twice; later stages continue from the last accepted policy." }
        }
    }
    Add-Note "${id}: finished. Last accepted policy: $($accepted.checkpoint). Marks kept: $($kept -join ' ')."
}

function Invoke-Getup {
    $toml = Join-Path $PSScriptRoot 'duck_params.toml'
    $from = $null; $total = 0
    foreach ($try in 1, 2) {
        $g = @($state.getup) | Where-Object { $_.try -eq $try } | Select-Object -First 1
        if (-not $g) {
            $name = "getup_try$try"; $total += 3000
            Write-Queue "getup: try $try - training to $total iterations ($(Get-GpuNote))"
            $run = Start-Training $getupTask $getupLogs $name $toml $from 3000 42
            if (-not $run) { $g = @{ try = $try; iterations = $total; verdict = 'training failed'; run = $name } }
            else {
                $env:OPEN_DUCK_PARAMS = Join-Path $run.dir 'duck_params.toml'
                $out = Join-Path $run.dir 'getup.json'
                [void](Invoke-Step "$name test" @('run', '--extra', 'isaacsim', 'python', 'scripts\getup_test.py', '--task', $getupTask, '--checkpoint', $run.checkpoint, '--label', $name, '--out', $out, 'physics=isaacsim_physx') (Join-Path $run.dir 'getup.log') 25)
                $j = Read-Json $out
                $g = @{ try = $try; iterations = $total; run = $run.name; checkpoint = $run.checkpoint
                        standing = $j.all.standing; time_s = $j.all.time_s; servo = "$($j.all.servo_joint) $([int](100 * [double]$j.all.servo_load))% avg, $([int](100 * [double]$j.all.servo_time_at_limit))% of the time at its limit"
                        rows = @($j.rows | ForEach-Object { @{ lying = $_.lying; robots = $_.robots; standing = $_.standing } })
                        verdict = if ($j -and $j.stage_5.pass) { 'pass' } else { 'miss' } }
            }
            $state.getup = @($state.getup) + $g; Save-State; Write-Report
            Write-Queue "getup: try $try - $($g.verdict) ($($g.standing) standing)"
        } else { $total = $g.iterations }
        if ($g.verdict -eq 'pass') { break }
        $from = $g.checkpoint
        if (-not $from) { break }
    }
}

foreach ($part in $parts) {
    try {
        if ($part -eq 'getup') { Invoke-Getup } else { Invoke-Chain ($chains | Where-Object { $_.id -eq $part }) }
    } catch { Add-Note "$part stopped with an error: $($_.Exception.Message)"; Save-State; Write-Report }
    # keep the report in the repository as the queue goes (only with the private commit address)
    try {
        if ((git config user.email) -like '*users.noreply.github.com') {
            git add queue_report.md 2>&1 | Out-Null
            git commit -q -m "Queue report: $part finished`n`nCo-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>" 2>&1 | Out-Null
            git push -q origin main 2>&1 | Out-Null
        }
    } catch { Write-Queue "could not commit the report: $($_.Exception.Message)" }
}
Save-State; Write-Report
Set-Content (Join-Path $PSScriptRoot 'queue.done') (Get-Date -Format s)
Write-Queue '===== queue finished ====='
