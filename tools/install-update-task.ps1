param([string]$Pythonw = (Join-Path $env:USERPROFILE 'anaconda3\pythonw.exe'))
$ErrorActionPreference = 'Stop'
$profileRoot = Split-Path $PSScriptRoot -Parent
$scriptPath = Join-Path $PSScriptRoot 'update_languages.py'
if (-not (Test-Path -LiteralPath $Pythonw)) { throw 'Specify an installed pythonw.exe with -Pythonw.' }
$taskName = 'GitHub-Profile-Languages-RomchikChan'
$identity = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$action = New-ScheduledTaskAction -Execute $Pythonw -Argument ('"{0}" --push' -f $scriptPath) -WorkingDirectory $profileRoot
$triggers = @((New-ScheduledTaskTrigger -Daily -At '09:15'), (New-ScheduledTaskTrigger -AtLogOn -User $identity))
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -Hidden -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 5)
$principal = New-ScheduledTaskPrincipal -UserId $identity -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $triggers -Settings $settings -Principal $principal -Description 'Refresh aggregate language percentages using local GitHub CLI authentication.' -Force | Out-Null
Write-Output "Installed $taskName (daily at 09:15 and at logon)."
