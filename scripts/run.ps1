# run.ps1 — 一键启动后端
#
# 用途：自动设 PYTHONPATH + 启 uvicorn
# 用法：
#   .\scripts\run.ps1
#   .\scripts\run.ps1 -Port 8080
#   .\scripts\run.ps1 -NoCheck       # 跳过 health check

[CmdletBinding()]
param(
    [string]$ProjectDir = "D:\minimax-workspace\projects\transfer-20260901\agent-assist",
    [int]$Port = 8000,
    [string]$PyExec = "",
    [switch]$NoCheck,
    [switch]$Reload
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

# ---------- 颜色 ----------
function Write-Step { param($msg) Write-Host "==> $msg" -ForegroundColor Cyan }
function Write-Ok   { param($msg) Write-Host "✓  $msg" -ForegroundColor Green }
function Write-Warn { param($msg) Write-Host "⚠  $msg" -ForegroundColor Yellow }
function Write-Err  { param($msg) Write-Host "✗  $msg" -ForegroundColor Red }

# ---------- 探测 Python ----------
if (-not $PyExec) {
    $candidates = @("py", "python", "C:\Program Files\LibreOffice\program\python.exe", "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe")
    foreach ($c in $candidates) {
        try {
            $ver = & $c --version 2>&1
            if ($ver -match "Python 3\.") {
                $PyExec = $c
                Write-Step "Python: $PyExec ($ver)"
                break
            }
        } catch {}
    }
    if (-not $PyExec) {
        Write-Err "找不到 Python — 装 3.12.x 或用 -PyExec 指定路径"
        exit 1
    }
}

# ---------- 前置健康检查 ----------
if (-not $NoCheck) {
    Write-Step "运行 health check ..."
    & "$PSScriptRoot\check.ps1" -ProjectDir $ProjectDir -PyExec $PyExec
    if ($LASTEXITCODE -ne 0) {
        Write-Err "Health check 失败 — 用 -NoCheck 强启动（不推荐）"
        exit 1
    }
    Write-Host ""
}

# ---------- 设环境变量 ----------
$sitePackages = Join-Path $ProjectDir ".site-packages"
$backend = Join-Path $ProjectDir "backend"
$env:PYTHONPATH = "$sitePackages;$backend"
Write-Step "PYTHONPATH = $env:PYTHONPATH"

# ---------- 设 UTF-8 输出（解决 cp936 乱码） ----------
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONUTF8 = "1"

# ---------- 切换工作目录 ----------
Push-Location $backend
try {
    Write-Step "启动 uvicorn (port=$Port) ..."
    Write-Host ""

    $args = @(
        "-m", "uvicorn",
        "app.main:app",
        "--host", "127.0.0.1",
        "--port", $Port,
        "--log-level", "info"
    )
    if ($Reload) {
        $args += "--reload"
    }

    & $PyExec -X utf8 @args
}
finally {
    Pop-Location
}
