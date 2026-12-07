#requires -Version 5.1
<#
.SYNOPSIS
  One-command demo launcher for the Groww HDFC Mutual Fund FAQ assistant.

.DESCRIPTION
  Prepares the environment (`.env`, vector store), starts the backend and the
  frontend on the demo ports (8000 / 3000), waits for both to be ready, runs the
  automated demo pass, and opens the UI.

  Logs go to `.demo\backend*.log` and `.demo\frontend*.log`.

.PARAMETER NoBrowser
  Do not open the browser.

.PARAMETER NoChecks
  Skip the automated demo pass (`backend\scripts\demo_check.py`).

.PARAMETER NoWait
  Return immediately after starting and verifying. Servers keep running; stop
  them with `scripts\stop-demo.ps1`.

.EXAMPLE
  .\scripts\demo.ps1

.EXAMPLE
  .\scripts\demo.ps1 -NoBrowser -NoChecks
#>
[CmdletBinding()]
param(
    [switch]$NoBrowser,
    [switch]$NoChecks,
    [switch]$NoWait
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$backendDir = Join-Path $root "backend"
$frontendDir = Join-Path $root "frontend"
$logDir = Join-Path $root ".demo"
$backendUrl = "http://127.0.0.1:8000"
$frontendUrl = "http://127.0.0.1:3000"
$demoUrl = "http://localhost:3000"

New-Item -ItemType Directory -Force -Path $logDir | Out-Null

function Write-Step {
    param([string]$Message)
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Get-PythonPath {
    $venvPython = Join-Path $root ".venv\Scripts\python.exe"
    if (Test-Path $venvPython) {
        return $venvPython
    }
    Write-Warning "Virtualenv not found at .venv; falling back to 'python' on PATH."
    return "python"
}

function Test-PortInUse {
    param([int]$Port)
    $listener = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue
    return [bool]$listener
}

function Wait-HttpOk {
    param([string]$Url, [int]$TimeoutSeconds)
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        try {
            $response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 3
            if ($response.StatusCode -eq 200) {
                return $true
            }
        } catch {
            # Not up yet.
        }
        Start-Sleep -Milliseconds 500
    }
    return $false
}

function Wait-LogPattern {
    param([string]$Path, [string]$Pattern, [int]$TimeoutSeconds)
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        $content = Get-Content -Path $Path -Raw -ErrorAction SilentlyContinue
        if ($content -and $content -match $Pattern) {
            return $true
        }
        Start-Sleep -Milliseconds 500
    }
    return $false
}

function Stop-ProcessTree {
    param([int]$ProcessId)
    if ($ProcessId -and (Get-Process -Id $ProcessId -ErrorAction SilentlyContinue)) {
        & taskkill.exe /PID $ProcessId /T /F 2>&1 | Out-Null
    }
}

$python = Get-PythonPath
$backendProcess = $null
$frontendProcess = $null
$keepRunning = $false

try {
    if (-not (Test-Path (Join-Path $root ".env"))) {
        Copy-Item (Join-Path $root ".env.example") (Join-Path $root ".env")
        Write-Warning "Created .env from .env.example. Set GROQ_API_KEY for LLM answers (the grounded fallback works without it)."
    }

    if (-not (Test-Path (Join-Path $root "chroma_store"))) {
        Write-Step "Vector store missing - running ingestion (needs internet)"
        Push-Location $backendDir
        try {
            & $python -m scripts.ingest
        } finally {
            Pop-Location
        }
        if ($LASTEXITCODE -ne 0) {
            throw "Ingestion failed. Fix the error above, then re-run this script."
        }
    }

    foreach ($port in @(8000, 3000)) {
        if (Test-PortInUse -Port $port) {
            throw "Port $port is already in use. Run scripts\stop-demo.ps1, or close the process using it."
        }
    }

    Write-Step "Starting backend on $backendUrl"
    $backendProcess = Start-Process -FilePath $python `
        -ArgumentList "-m", "uvicorn", "app.main:app", "--port", "8000" `
        -WorkingDirectory $backendDir -PassThru -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $logDir "backend.log") `
        -RedirectStandardError (Join-Path $logDir "backend.err.log")

    if (-not (Wait-HttpOk -Url "$backendUrl/health" -TimeoutSeconds 90)) {
        throw "Backend did not become healthy. See .demo\backend.err.log"
    }
    Write-Host "    backend ready"

    if (Wait-LogPattern -Path (Join-Path $logDir "backend.err.log") -Pattern "warmup complete" -TimeoutSeconds 90) {
        Write-Host "    embedding warm-up complete"
    } else {
        Write-Warning "Warm-up not confirmed after 90s; the first question may be slow."
    }

    $hasProductionBuild = Test-Path (Join-Path $frontendDir ".next\BUILD_ID")
    if ($hasProductionBuild) {
        $npmArgs = @("run", "start")
        Write-Step "Starting frontend (production build) on $frontendUrl"
    } else {
        $npmArgs = @("run", "dev")
        Write-Step "Starting frontend (dev server) on $frontendUrl"
    }

    $frontendProcess = Start-Process -FilePath "npm.cmd" -ArgumentList $npmArgs `
        -WorkingDirectory $frontendDir -PassThru -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $logDir "frontend.log") `
        -RedirectStandardError (Join-Path $logDir "frontend.err.log")

    if (-not (Wait-HttpOk -Url $frontendUrl -TimeoutSeconds 120)) {
        throw "Frontend did not become ready. See .demo\frontend.err.log"
    }
    Write-Host "    frontend ready"

    $checksPassed = $true
    if (-not $NoChecks) {
        Write-Step "Running the automated demo pass"
        Push-Location $backendDir
        try {
            & $python -m scripts.demo_check --base-url $backendUrl
        } finally {
            Pop-Location
        }
        $checksPassed = ($LASTEXITCODE -eq 0)
        if (-not $checksPassed) {
            Write-Warning "Demo checks failed. Review the table above before presenting."
        }
    }

    if (-not $NoBrowser) {
        Start-Process $demoUrl
    }

    Write-Host ""
    Write-Host "Demo is up:" -ForegroundColor Green
    Write-Host "  UI      $demoUrl"
    Write-Host "  API     $backendUrl/docs"
    Write-Host "  logs    .demo\backend.err.log, .demo\frontend.err.log"
    if (-not $checksPassed) {
        Write-Host "  checks  FAILED" -ForegroundColor Yellow
    } else {
        Write-Host "  checks  PASS"
    }
    Write-Host ""
    Write-Host "Walkthrough: DEMO.md (welcome -> fact -> refusal -> performance -> out-of-scope -> PII)."
    Write-Host ""

    if ($NoWait) {
        $keepRunning = $true
        Write-Host "Left running (NoWait). Stop with scripts\stop-demo.ps1."
        return
    }

    [void](Read-Host "Press Enter to stop the demo servers")
}
finally {
    if ($keepRunning) {
        # Servers are intentionally left running.
    } else {
        Write-Step "Stopping demo servers"
        if ($frontendProcess) {
            Stop-ProcessTree -ProcessId $frontendProcess.Id
        }
        if ($backendProcess) {
            Stop-ProcessTree -ProcessId $backendProcess.Id
        }
    }
}
