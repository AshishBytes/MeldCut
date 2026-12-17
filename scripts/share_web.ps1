param(
    [int]$Port = 8766
)

$ErrorActionPreference = "Stop"
$localUrl = "http://127.0.0.1:$Port"

try {
    $health = Invoke-RestMethod "$localUrl/api/health" -TimeoutSec 10
    if ($health.application -eq "AI Video Studio") {
        throw "An older AI Video Studio server is running at $localUrl. Restart start.bat to launch MeldCut."
    }
    if ($health.application -ne "MeldCut" -or $health.status -ne "ready") {
        throw "The endpoint answered, but it is not the MeldCut server."
    }
}
catch {
    Write-Host "MeldCut is not running at $localUrl. Run start.bat first, then run share.bat." -ForegroundColor Yellow
    exit 1
}

$ngrok = Get-Command ngrok -ErrorAction SilentlyContinue
$cloudflared = Get-Command cloudflared -ErrorAction SilentlyContinue
if (-not $ngrok) {
    $localNgrok = Join-Path $env:LOCALAPPDATA "ngrok\ngrok.exe"
    if (Test-Path -LiteralPath $localNgrok) { $ngrok = Get-Item -LiteralPath $localNgrok }
}
if (-not $cloudflared) {
    $localCloudflared = Join-Path $env:LOCALAPPDATA "cloudflared\cloudflared.exe"
    if (Test-Path -LiteralPath $localCloudflared) { $cloudflared = Get-Item -LiteralPath $localCloudflared }
}

$ngrokPath = if ($ngrok) { if ($ngrok.PSObject.Properties.Name -contains "Source") { $ngrok.Source } else { $ngrok.FullName } }
$cloudflaredPath = if ($cloudflared) { if ($cloudflared.PSObject.Properties.Name -contains "Source") { $cloudflared.Source } else { $cloudflared.FullName } }

if ($ngrok) {
    Write-Host "Starting an ngrok tunnel to $localUrl" -ForegroundColor Cyan
    Write-Host "The public forwarding URL will appear below. Keep this window open." -ForegroundColor Cyan
    $ngrokArgs = @("http", $Port, "--host-header=rewrite")
    $tunnelUser = [Environment]::GetEnvironmentVariable("MELDCUT_TUNNEL_USER")
    if (-not $tunnelUser) { $tunnelUser = [Environment]::GetEnvironmentVariable("AI_VIDEO_STUDIO_TUNNEL_USER") }
    $tunnelPassword = [Environment]::GetEnvironmentVariable("MELDCUT_TUNNEL_PASSWORD")
    if (-not $tunnelPassword) { $tunnelPassword = [Environment]::GetEnvironmentVariable("AI_VIDEO_STUDIO_TUNNEL_PASSWORD") }
    if ($tunnelUser -and $tunnelPassword) {
        $ngrokArgs += @("--basic-auth", "$tunnelUser`:$tunnelPassword")
        Write-Host "ngrok basic authentication is enabled for this tunnel." -ForegroundColor Green
    }
    else {
        Write-Host "No tunnel authentication is configured; share the URL only with your tester." -ForegroundColor Yellow
        Write-Host "Optional: set MELDCUT_TUNNEL_USER and MELDCUT_TUNNEL_PASSWORD before running share.bat." -ForegroundColor Gray
    }
    & $ngrokPath @ngrokArgs
    exit $LASTEXITCODE
}

if ($cloudflared) {
    Write-Host "Starting a Cloudflare quick tunnel to $localUrl" -ForegroundColor Cyan
    Write-Host "The public trycloudflare.com URL will appear below. Keep this window open." -ForegroundColor Cyan
    $cloudflaredArgs = @("tunnel", "--protocol", "http2", "--url", $localUrl)
    $allowedMail = [Environment]::GetEnvironmentVariable("MELDCUT_TUNNEL_ALLOWED_MAIL")
    if (-not $allowedMail) { $allowedMail = [Environment]::GetEnvironmentVariable("AI_VIDEO_STUDIO_TUNNEL_ALLOWED_MAIL") }
    if ($allowedMail) {
        foreach ($address in ($allowedMail -split "," | ForEach-Object { $_.Trim() } | Where-Object { $_ })) {
            $cloudflaredArgs += @("--allowed-mail", $address)
        }
        Write-Host "Cloudflare email access restriction is enabled." -ForegroundColor Green
    }
    else {
        Write-Host "No tunnel authentication is configured; share the URL only with your tester." -ForegroundColor Yellow
        Write-Host "Optional: set MELDCUT_TUNNEL_ALLOWED_MAIL before running share.bat." -ForegroundColor Gray
    }
    Write-Host "Cloudflare Quick Tunnels do not carry Server-Sent Events; render/job progress may need refresh." -ForegroundColor Yellow
    & $cloudflaredPath @cloudflaredArgs
    exit $LASTEXITCODE
}

Write-Host "No tunnel client was found." -ForegroundColor Yellow
Write-Host "Install ngrok or cloudflared, make sure its command is on PATH, then run share.bat again." -ForegroundColor Yellow
Write-Host "The local app remains available at $localUrl." -ForegroundColor Gray
exit 1
