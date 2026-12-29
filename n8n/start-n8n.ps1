# Starts the free self-hosted n8n installed in D:\n8n (program, Node 24, data and temp files all on D:).
# It listens on this PC only: http://localhost:5678. Stop it with Ctrl+C.
$root = 'D:\n8n'
$env:PATH = "$root\node;$env:PATH"
$env:N8N_USER_FOLDER = "$root\data"
$env:TEMP = $env:TMP = "$root\tmp"
$env:N8N_LISTEN_ADDRESS = '127.0.0.1'
$env:N8N_PORT = '5678'
$env:GENERIC_TIMEZONE = 'Asia/Colombo'
$env:N8N_DIAGNOSTICS_ENABLED = 'false'
# N8N_PUBLIC_URL in .env is the public HTTPS address; the WhatsApp Trigger registers it with Meta.
$pub = Select-String -Path "$PSScriptRoot\..\.env" -Pattern '^N8N_PUBLIC_URL=(.+)$' -ErrorAction SilentlyContinue
if ($pub) { $env:WEBHOOK_URL = $pub.Matches[0].Groups[1].Value.Trim() }
if (-not $env:WEBHOOK_URL) { $env:WEBHOOK_URL = 'http://localhost:5678/' }
if ($args.Count -eq 0) { $args = @('start') }
& "$root\node\node.exe" "$root\app\node_modules\n8n\bin\n8n" @args
exit $LASTEXITCODE
