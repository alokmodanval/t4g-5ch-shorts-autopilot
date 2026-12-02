# Register daily Windows Task Scheduler jobs (10:00 PM render+schedule + 07:00 AM catch-up retry)
$py = "C:\Users\alok\.gemini\antigravity\scratch\Tools4Genz_Promotion\.venv\Scripts\python.exe"
$script = "C:\Users\alok\.gemini\antigravity\scratch\T4G_Master_Autopilot\run_autopilot.py"

$actionDaily = New-ScheduledTaskAction -Execute $py -Argument "`"$script`" --publish-mode schedule_6am --wait-net-mins 30" -WorkingDirectory "C:\Users\alok\.gemini\antigravity\scratch\T4G_Master_Autopilot"
$trigDaily = New-ScheduledTaskTrigger -Daily -At 10:00PM
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

Register-ScheduledTask -TaskName "T4G_5Channel_Daily_Autopilot" -Action $actionDaily -Trigger $trigDaily -Settings $settings -Force
Write-Host "Registered T4G_5Channel_Daily_Autopilot (10:00 PM Daily + StartWhenAvailable Catch-Up)"

$actionCatch = New-ScheduledTaskAction -Execute $py -Argument "`"$script`" --catch-up-only" -WorkingDirectory "C:\Users\alok\.gemini\antigravity\scratch\T4G_Master_Autopilot"
$trigCatch = New-ScheduledTaskTrigger -Daily -At 07:00AM
Register-ScheduledTask -TaskName "T4G_5Channel_CatchUp_Check" -Action $actionCatch -Trigger $trigCatch -Settings $settings -Force
Write-Host "Registered T4G_5Channel_CatchUp_Check (07:00 AM Catch-Up)"
