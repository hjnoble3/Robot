# Waits until no play viewer is open, then runs the stronger-shove study (IMU-only vs foot switches).
$host.UI.RawUI.WindowTitle = 'Duck shove study (waits for the viewer to close)'
Set-Location $PSScriptRoot
while (@(Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'python' -and $_.CommandLine -match 'isaaclab.*\splay\s' }).Count -gt 0) {
    Write-Host "$(Get-Date -Format 'HH:mm:ss')  viewer is open - waiting for it to close"; Start-Sleep 15
}
Write-Host 'viewer closed - starting training (about 2.5 hours). Progress: sensor_study.log'
.\sensor_study.ps1 -Robots 4096 -Only sensors_imu_only, sensors_foot_switch -PushSpeed 0.5 -Suffix _push05
