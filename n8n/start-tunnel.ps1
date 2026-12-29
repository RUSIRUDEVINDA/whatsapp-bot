# Opens the public HTTPS address in N8N_PUBLIC_URL (.env) for Meta. Stop it with Ctrl+C.
$url = (Select-String -Path "$PSScriptRoot\..\.env" -Pattern '^N8N_PUBLIC_URL=(.+)$').Matches[0].Groups[1].Value.Trim().TrimEnd('/')
& "D:\ngrok-v3-stable-windows-amd64\ngrok.exe" http 127.0.0.1:5678 --url $url --traffic-policy-file "$PSScriptRoot\ngrok-policy.yml" --log stdout --log-level warn
