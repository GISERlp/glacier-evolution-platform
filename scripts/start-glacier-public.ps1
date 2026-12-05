<#
.SYNOPSIS
  Start the production static preview server for glacier.ptpe.cloud (Cloudflare Tunnel).
.DESCRIPTION
  Builds dist/ (unless -SkipBuild is passed) and serves it via `vite preview`
  on fixed port 4178 (strictPort: true, allowedHosts: glacier.ptpe.cloud).
  Never terminates existing services if port 4178 is already listening.
#>
[CmdletBinding()]
param(
  [switch]$SkipBuild,
  [int]$Port = 4178
)

$ErrorActionPreference = 'Stop'
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location -LiteralPath $RepoRoot

$existing = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue
if ($existing) {
  $pids = ($existing | Select-Object -ExpandProperty OwningProcess -Unique) -join ', '
  Write-Warning "Port $Port is already listening (PID: $pids). Existing process was not stopped."
  Write-Host "Verify health: http://127.0.0.1:$Port/  |  Public URL: https://glacier.ptpe.cloud"
  exit 0
}

if (-not $SkipBuild) {
  Write-Host "[glacier-public] Building production bundle (npm run build)..."
  npm run build
  if ($LASTEXITCODE -ne 0) {
    throw "Production build failed with exit code $LASTEXITCODE"
  }
}

if (-not (Test-Path (Join-Path $RepoRoot 'dist\index.html'))) {
  throw "dist\index.html not found. Run without -SkipBuild first."
}

Write-Host "[glacier-public] Starting static preview server on http://127.0.0.1:$Port (glacier.ptpe.cloud)..."
npm run preview -- --port $Port
