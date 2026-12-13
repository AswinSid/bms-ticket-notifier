param([switch]$TestAlert)
$ErrorActionPreference = 'Stop'
$dir = Join-Path $env:LOCALAPPDATA 'BMS-Salem-20261217'
$log = Join-Path $dir 'checks.log'
$env:BMS_STATE_FILE = Join-Path $dir 'state.json'
$env:BMS_TIME = ''
$env:PYTHONUTF8 = '1'
if ((Get-Date) -ge [datetime]'2026-12-18') { exit 0 }
Add-Content $log "$(Get-Date -Format s) Starting check (test=$TestAlert)" -Encoding UTF8
try {
    $secret = Get-Content -LiteralPath "$dir\slack.dpapi" | ConvertTo-SecureString
    $env:SLACK_WEBHOOK_URL = [System.Net.NetworkCredential]::new('', $secret).Password
    $options = @('--rotate')
    if ($TestAlert) { $options = @('--test') }
    & "$PSScriptRoot\.venv\Scripts\python.exe" "$PSScriptRoot\main.py" @options 2>&1 |
        ForEach-Object { Add-Content $log "$(Get-Date -Format s) $_" -Encoding UTF8 }
    $result = $LASTEXITCODE
    Add-Content $log "$(Get-Date -Format s) Exit $result" -Encoding UTF8
    exit $result
} catch {
    Add-Content $log "$(Get-Date -Format s) Check failed at line $($_.InvocationInfo.ScriptLineNumber) $($_.Exception.GetType().Name)" -Encoding UTF8
    exit 1
} finally {
    $env:SLACK_WEBHOOK_URL = $null
}
