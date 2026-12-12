<#
.SYNOPSIS
Launch ScopeWise as a hosted server backed by the local RTX laptop GPU.

Starts:
  1. Ollama check & model warm-up (eval/preflight.py)
  2. Streamlit UI on 127.0.0.1:<StreamlitPort> (CORS/XSRF relaxed for reverse proxy)
  3. Unified FastAPI + WebSocket Gateway on 127.0.0.1:<GatewayPort>
  4. Optional ngrok HTTPS tunnel exposing <GatewayPort> on one public URL

.EXAMPLE
  .\scripts\start_server.ps1 -Domain scopewise-5060.ngrok-free.app
  .\scripts\start_server.ps1 -LocalOnly
#>
param(
    [string]$Domain = $env:NGROK_DOMAIN,
    [int]$GatewayPort = 8080,
    [int]$StreamlitPort = 8501,
    [switch]$LocalOnly,
    [switch]$FakeModels
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $RepoRoot

$Python = Join-Path $RepoRoot ".venv\Scripts\python.exe"
$Uvicorn = Join-Path $RepoRoot ".venv\Scripts\uvicorn.exe"
$Streamlit = Join-Path $RepoRoot ".venv\Scripts\streamlit.exe"
if (-not (Test-Path $Python)) { throw "Missing .venv Python at $Python" }

# Clear preview/override variables unless explicitly running fake smoke mode
$env:OLLAMA_HOST = "http://localhost:11434"
$env:GALENT_STREAMLIT_HOST = "127.0.0.1"
$env:GALENT_STREAMLIT_PORT = "$StreamlitPort"
$env:PYTHONUNBUFFERED = "1"
if ($FakeModels) {
    $env:GALENT_FAKE_MODELS = "1"
    Remove-Item Env:GALENT_PREVIEW -ErrorAction SilentlyContinue
} else {
    Remove-Item Env:GALENT_FAKE_MODELS -ErrorAction SilentlyContinue
    Remove-Item Env:GALENT_PREVIEW -ErrorAction SilentlyContinue
    Remove-Item Env:GALENT_ASSUMPTIONS -ErrorAction SilentlyContinue
}

# Report GPU
$gpu = (& nvidia-smi --query-gpu=name,memory.total --format=csv,noheader 2>$null | Select-Object -First 1)
if (-not $gpu) { $gpu = "No NVIDIA GPU detected (CPU fallback)" }
Write-Host "=== ScopeWise Server Launcher ===" -ForegroundColor Cyan
Write-Host "Repo: $RepoRoot"
Write-Host "GPU : $gpu"

# Ensure Ollama is running & warm if real models
if (-not $FakeModels) {
    try {
        $null = Invoke-RestMethod -Uri "http://localhost:11434/api/tags" -TimeoutSec 3
    } catch {
        Write-Host "Starting Ollama background daemon..." -ForegroundColor Yellow
        Start-Process -FilePath "ollama" -ArgumentList "serve" -WindowStyle Hidden
        Start-Sleep -Seconds 3
    }
    Write-Host "Running pre-flight & warming local Ollama models..."
    & $Python "eval\preflight.py"
    if ($LASTEXITCODE -ne 0) { throw "Pre-flight failed. Check Ollama & models." }
}

$procs = @()
try {
    $stArgs = @(
        "run", "app\streamlit_app.py",
        "--server.port", "$StreamlitPort",
        "--server.address", "127.0.0.1",
        "--server.headless", "true",
        "--server.enableCORS", "false",
        "--server.enableXsrfProtection", "false",
        "--browser.gatherUsageStats", "false"
    )
    Write-Host "Starting Streamlit on 127.0.0.1:$StreamlitPort..."
    $pSt = Start-Process -FilePath $Streamlit -ArgumentList $stArgs -WorkingDirectory $RepoRoot -PassThru -NoNewWindow
    $procs += $pSt

    $gwArgs = @(
        "server.gateway:app",
        "--host", "127.0.0.1",
        "--port", "$GatewayPort",
        "--ws-ping-interval", "20",
        "--ws-ping-timeout", "20"
    )
    Write-Host "Starting Unified Gateway (UI + /api/*) on 127.0.0.1:$GatewayPort..."
    $pGw = Start-Process -FilePath $Uvicorn -ArgumentList $gwArgs -WorkingDirectory $RepoRoot -PassThru -NoNewWindow
    $procs += $pGw

    # Wait until both /api/health and Streamlit /_stcore/health answer 200
    $ready = $false
    for ($i = 0; $i -lt 45; $i++) {
        Start-Sleep -Seconds 1
        try {
            $rApi = Invoke-WebRequest -Uri "http://127.0.0.1:$GatewayPort/api/health" -UseBasicParsing -TimeoutSec 2
            $rUi  = Invoke-WebRequest -Uri "http://127.0.0.1:$GatewayPort/_stcore/health" -UseBasicParsing -TimeoutSec 2
            if ($rApi.StatusCode -eq 200 -and $rUi.StatusCode -eq 200) {
                $ready = $true
                break
            }
        } catch {}
    }
    if (-not $ready) { throw "Gateway/Streamlit failed to become healthy within 45s." }

    Write-Host ""
    Write-Host "Local URLs READY:" -ForegroundColor Green
    Write-Host "  Streamlit App : http://127.0.0.1:$GatewayPort/"
    Write-Host "  API Swagger   : http://127.0.0.1:$GatewayPort/api/docs"
    Write-Host "  API Health    : http://127.0.0.1:$GatewayPort/api/health"

    if (-not $LocalOnly) {
        $ngrokCmd = Get-Command ngrok -ErrorAction SilentlyContinue
        if (-not $ngrokCmd) { throw "ngrok not found in PATH. Install ngrok and run: ngrok config add-authtoken <TOKEN>" }

        $ngArgs = @("http", "$GatewayPort")
        if ($Domain) {
            $cleanDomain = $Domain -replace "^https?://", "" -replace "/.*$", ""
            $ngArgs += @("--domain=$cleanDomain")
        }
        Write-Host "Starting ngrok tunnel ($($ngArgs -join ' '))..."
        $pNg = Start-Process -FilePath $ngrokCmd.Source -ArgumentList $ngArgs -WorkingDirectory $RepoRoot -PassThru -NoNewWindow
        $procs += $pNg

        $publicUrl = $null
        for ($i = 0; $i -lt 20; $i++) {
            Start-Sleep -Seconds 1
            if ($pNg.HasExited) {
                throw "ngrok exited early (code $($pNg.ExitCode)). Verify authtoken/domain in ngrok dashboard."
            }
            try {
                $tunnels = Invoke-RestMethod -Uri "http://127.0.0.1:4040/api/tunnels" -TimeoutSec 2
                $httpsTunnel = $tunnels.tunnels | Where-Object { $_.public_url -like "https://*" } | Select-Object -First 1
                if ($httpsTunnel) {
                    $publicUrl = $httpsTunnel.public_url.TrimEnd("/")
                    break
                }
            } catch {}
        }

        if ($publicUrl) {
            Write-Host ""
            Write-Host "=== PUBLIC LIVE SERVER ONLINE ===" -ForegroundColor Green
            Write-Host "  Public Gateway / Streamlit : $publicUrl/"
            Write-Host "  Public FastAPI Swagger     : $publicUrl/api/docs"
            Write-Host "  Netlify Connected Portal   : https://scopewisee.netlify.app/?server=$publicUrl#live-server"
        } else {
            Write-Host "ngrok started but tunnel URL could not be read from http://127.0.0.1:4040" -ForegroundColor Yellow
        }
    }

    Write-Host ""
    Write-Host "Server running. Press Ctrl+C to stop all processes cleanly." -ForegroundColor Cyan
    while ($true) {
        Start-Sleep -Seconds 2
        foreach ($p in $procs) {
            if ($p.HasExited) { throw "Background server process (PID $($p.Id)) exited unexpectedly." }
        }
    }
}
finally {
    Write-Host "Stopping ScopeWise server processes..." -ForegroundColor Yellow
    foreach ($p in $procs) {
        if ($p -and -not $p.HasExited) {
            Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
        }
    }
}
