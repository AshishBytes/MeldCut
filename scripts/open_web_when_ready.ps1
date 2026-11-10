$ErrorActionPreference = "SilentlyContinue"
$uri = "http://127.0.0.1:8766"
$deadline = (Get-Date).AddSeconds(60)

while ((Get-Date) -lt $deadline) {
    try {
        $response = Invoke-WebRequest -Uri $uri -UseBasicParsing -TimeoutSec 2
        if ($response.StatusCode -eq 200) {
            Start-Process $uri
            exit 0
        }
    }
    catch {
        Start-Sleep -Milliseconds 500
    }
}

exit 1
