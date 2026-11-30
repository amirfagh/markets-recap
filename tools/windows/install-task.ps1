# One-time setup: run download-videos.ps1 every evening at 19:30, 21:00 and 23:00,
# and whenever you log in (so days missed while the PC was off are caught up).
# Run from the folder that holds both scripts:
#   powershell -ExecutionPolicy Bypass -File .\install-task.ps1

$script = Join-Path $PSScriptRoot "download-videos.ps1"
if (-not (Test-Path $script)) { throw "download-videos.ps1 not found next to this file" }

$action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$script`""
$triggers = @(
    (New-ScheduledTaskTrigger -Daily -At "19:30"),
    (New-ScheduledTaskTrigger -Daily -At "21:00"),
    (New-ScheduledTaskTrigger -Daily -At "23:00"),
    (New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME)
)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 30)

Register-ScheduledTask -TaskName "Markets30 - download videos" -Action $action -Trigger $triggers `
    -Settings $settings -Description "Copies the daily Markets in 30 Seconds videos to the Desktop folder" `
    -Force | Out-Null

Write-Host "Scheduled task 'Markets30 - download videos' installed (19:30, 21:00, 23:00 and at log-on)."
Write-Host "Running it once now..."
& $script
