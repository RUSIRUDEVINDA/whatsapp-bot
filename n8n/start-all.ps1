# Starts the bot, n8n and the ngrok tunnel, each in its own window. Anything already running is left alone.
# Close a window to stop that part.
$root = Split-Path $PSScriptRoot -Parent

function Test-Port($port) { [bool](Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) }

function Start-Part($name, $running, $command) {
    if ($running) { Write-Host "$name is already running"; return }
    Start-Process pwsh -WorkingDirectory $root -ArgumentList '-NoExit', '-ExecutionPolicy', 'Bypass', '-Command', $command
    Write-Host "Started $name"
}

Start-Part 'Bot' (Test-Port 8000) '.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000'
Start-Part 'n8n' (Test-Port 5678) '.\n8n\start-n8n.ps1'
Start-Part 'Tunnel' ([bool](Get-Process ngrok -ErrorAction SilentlyContinue)) '.\n8n\start-tunnel.ps1'
