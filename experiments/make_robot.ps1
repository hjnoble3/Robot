# Builds a variant of the robot with different leg proportions and installs it as a model the task can load.
#   .\make_robot.ps1 -Name legs125 -Upper 1.25 -Lower 1.25
# Then set, in a params file:   [body]  model = "gen_legs125"
# Needs the Open_Duck_Mini repository next to this project and Isaac Sim in C:\isaacsim. Close Isaac Sim viewers first.
param(
    [Parameter(Mandatory)][string]$Name,
    [double]$Upper = 1.0,      # upper leg length relative to stock
    [double]$Lower = 1.0,      # lower leg length relative to stock
    [double]$HipWidth = 0.0    # [m] extra sideways distance of each hip from the centre
)
$ErrorActionPreference = 'Stop'
$here   = $PSScriptRoot
$srcDir = Join-Path (Split-Path $here) 'Open_Duck_Mini\mini_bdx\robots\open_duck_mini_v2'
$model  = "gen_$Name"
$urdf   = Join-Path $srcDir "robot_$model.urdf"      # next to the original so mesh paths still resolve
$work   = Join-Path (Split-Path $here) 'open_duck_mini_usd'
$dst    = Join-Path $here "src\open_duck_lab\assets\data\$model"
$stock  = Join-Path $here 'src\open_duck_lab\assets\data\open_duck_mini_v2\open_duck_mini_v2.usda'
$py     = Join-Path $here '.venv\Scripts\python.exe'

New-Item -ItemType Directory -Force $dst | Out-Null
& $py -I (Join-Path $here 'scripts\make_robot.py') (Join-Path $srcDir 'robot_isaac.urdf') $urdf (Join-Path $dst 'model_info.json') --upper $Upper --lower $Lower --hip-width $HipWidth
if ($LASTEXITCODE -ne 0) { throw 'make_robot.py failed' }

if (Test-Path "$work\robot_$model") { Remove-Item "$work\robot_$model" -Recurse -Force }
$env:OMNI_KIT_ACCEPT_EULA = 'YES'
Push-Location C:\isaacsim
try {
    & .\python.bat 'C:\isaacsim\standalone_examples\api\isaacsim.asset.importer.urdf\urdf_import.py' --urdf $urdf --usd-path $work `
        --no-fix-base --joint-target-type position --override-joint-stiffness 9.5 --override-joint-damping 1.0 2>&1 |
        ForEach-Object { "$_" } | Where-Object { $_ -match 'Importing|Success|Fail|\[Error\]|Import complete|Traceback|Exception' } |
        Select-Object -First 15
} finally { Pop-Location }
if (-not (Test-Path "$work\robot_$model\payloads\Physics\physics.usda")) { throw "conversion produced no model in $work\robot_$model" }

if (Test-Path "$dst\payloads") { Remove-Item "$dst\payloads" -Recurse -Force }
Copy-Item "$work\robot_$model\payloads" $dst -Recurse
Copy-Item $stock "$dst\open_duck_mini_v2.usda" -Force
"installed model '$model' in $dst"
