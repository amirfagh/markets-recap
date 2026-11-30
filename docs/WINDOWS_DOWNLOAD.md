# Automatic daily download on Windows

Every evening (~19:05 Israel time, Mon–Sat) the cloud run publishes that day's videos to the
`daily-videos` branch. This sets up your PC to download them into
`C:\Users\Amir\Desktop\intsa30sec\{en,ar,he}` at 19:10, replacing the previous day's files.

## One-time setup (5 minutes)

1. Install **Git for Windows** (done).
2. Put `get-videos.ps1` into `C:\Users\Amir\Desktop\intsa30sec\`.
   If your language folders are not called `en`, `ar`, `he`, edit the `$Folders` line at the top.
3. Open **PowerShell** and run it once by hand (a browser window asks you to log in to GitHub, once):
   ```powershell
   powershell -ExecutionPolicy Bypass -File "C:\Users\Amir\Desktop\intsa30sec\get-videos.ps1"
   ```
4. Schedule it (Mon–Sat 19:10; if the PC is off then, it runs when you turn it on):
   ```powershell
   $a = New-ScheduledTaskAction -Execute "powershell.exe" -Argument '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "C:\Users\Amir\Desktop\intsa30sec\get-videos.ps1"'
   $t = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday,Saturday -At 19:10
   $s = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 2)
   Register-ScheduledTask -TaskName "Markets30 videos" -Action $a -Trigger $t -Settings $s
   ```

## Checking it
- `download-log.txt` in the folder shows every run.
- Test any time: Task Scheduler → **Markets30 videos** → **Run**.
- Remove: `Unregister-ScheduledTask -TaskName "Markets30 videos"`.
