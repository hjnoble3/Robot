# Waits for the knee study to finish, then runs the speed study.
$host.UI.RawUI.WindowTitle = 'Duck speed study (waits for the knee study)'
Set-Location $PSScriptRoot
while (-not (Test-Path knee_study.done)) { Write-Host "$(Get-Date -Format 'HH:mm:ss')  knee study still running - waiting"; Start-Sleep 60 }
Write-Host 'knee study finished - starting the speed study. Progress: speed_study.log'
.\speed_study.ps1
