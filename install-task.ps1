$ErrorActionPreference = 'Stop'
$name = 'BMS-Salem-20261217'
$start = (Get-Date).AddSeconds(25)
$end = [datetime]'2026-12-18T00:00:00'
if ($start -ge $end) { throw 'Monitoring period has ended.' }
if (!(Test-Path "$env:LOCALAPPDATA\$name\slack.dpapi")) { throw 'Configure the encrypted webhook first.' }
$trigger = New-ScheduledTaskTrigger -Once -At $start -RepetitionInterval (New-TimeSpan -Minutes 1) -RepetitionDuration ($end - $start)
$trigger.EndBoundary = $end.ToString('s')
$action = New-ScheduledTaskAction -Execute "$PSHOME\powershell.exe" -Argument ('-WindowStyle Hidden -NoProfile -NonInteractive -File "' + $PSScriptRoot + '\run-local.ps1"') -WorkingDirectory $PSScriptRoot
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 4)
Register-ScheduledTask -Force -TaskName $name -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description 'Check English Salem listings and post Slack updates through Dec 17, 2026.'
