# NIIKON BUST launcher: cloudflared tunnel (public HTTPS) + botApp.py
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File start.ps1
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $dir

Write-Host "=== NIIKON BUST launcher ===" -ForegroundColor Magenta

# 1) Reuse the existing tunnel if it still answers -> keeps the same public URL
$reuse = $false
if ((Get-Process cloudflared -ErrorAction SilentlyContinue) -and (Test-Path "$dir\tunnel_url.txt")) {
    $old = (Get-Content "$dir\tunnel_url.txt" -Raw).Trim()
    if ($old.StartsWith("https://")) {
        try {
            $r = Invoke-WebRequest -Uri "$old/api/catalog" -UseBasicParsing -TimeoutSec 12
            if ($r.StatusCode -eq 200) { $reuse = $true; Write-Host "Tunnel still alive, keeping: $old" -ForegroundColor Green }
        } catch { }
    }
}

if (-not $reuse) {
    # 2) Stop previous tunnel instance (if any) and start a fresh quick tunnel
    Get-Process cloudflared -ErrorAction SilentlyContinue | Stop-Process -Force
    Start-Sleep -Seconds 1
    Remove-Item "$dir\tunnel.log" -ErrorAction SilentlyContinue

    Start-Process -FilePath "$dir\cloudflared.exe" `
        -ArgumentList "tunnel","--url","http://localhost:8080","--no-autoupdate","--protocol","http2" `
        -RedirectStandardError "$dir\tunnel.log" -WindowStyle Hidden | Out-Null

    $url = $null
    for ($i = 0; $i -lt 45; $i++) {
        Start-Sleep -Seconds 1
        if (Test-Path "$dir\tunnel.log") {
            $m = Select-String -Path "$dir\tunnel.log" -Pattern "https://[a-z0-9-]+\.trycloudflare\.com"
            if ($m) { $url = $m[0].Matches[0].Value; break }
        }
    }
    if (-not $url) {
        Write-Host "Tunnel failed to start. See tunnel.log" -ForegroundColor Red
        Get-Content "$dir\tunnel.log" -Tail 15 -ErrorAction SilentlyContinue
        exit 1
    }
    Set-Content -Path "$dir\tunnel_url.txt" -Value $url -Encoding ASCII
    Write-Host "Tunnel: $url" -ForegroundColor Green
}

# 3) Stop a previous bot instance so there is no Telegram 409 conflict
Get-CimInstance Win32_Process -Filter "Name like 'python%'" |
    Where-Object { $_.CommandLine -like "*botApp.py*" } |
    ForEach-Object { Write-Host "Stopping old bot PID $($_.ProcessId)"; Stop-Process -Id $_.ProcessId -Force }
Start-Sleep -Seconds 1

# 4) Run the bot (this console keeps its logs)
Write-Host "Starting botApp.py ..." -ForegroundColor Cyan
python "$dir\botApp.py"
