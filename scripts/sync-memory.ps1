# sync-memory.ps1 — 把 Mavis 本地记忆打包到 G 盘项目目录
#
# 用途：换机器前一次性把 ~/.minimax/memory/（甚至整个 .minimax/）打包带走
# 默认输出：D:\minimax-workspace\projects\transfer-20260901\agent-assist\.migration\memory-<时间戳>.zip
#
# 用法：
#   .\scripts\sync-memory.ps1                    # 仅打包 memory/
#   .\scripts\sync-memory.ps1 -Full              # 打包整个 .minimax/（含 agents/、skills/、hooks/）
#   .\scripts\sync-memory.ps1 -WhatIf            # 预览，不执行
#   .\scripts\sync-memory.ps1 -OutputDir D:\bak  # 自定义输出目录

[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [switch]$Full,
    [string]$OutputDir = "D:\minimax-workspace\projects\transfer-20260901\agent-assist\.migration"
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

# ---------- 颜色输出 ----------
function Write-Step { param($msg) Write-Host "==> $msg" -ForegroundColor Cyan }
function Write-Ok   { param($msg) Write-Host "✓  $msg" -ForegroundColor Green }
function Write-Warn { param($msg) Write-Host "⚠  $msg" -ForegroundColor Yellow }
function Write-Err  { param($msg) Write-Host "✗  $msg" -ForegroundColor Red }

# ---------- 前置检查 ----------
$minimaxDir = Join-Path $env:USERPROFILE ".minimax"
if (-not (Test-Path $minimaxDir)) {
    Write-Err "找不到 $minimaxDir — 你没装过 Mavis 吗？"
    exit 1
}

$sourceDir = if ($Full) { $minimaxDir } else { Join-Path $minimaxDir "memory" }
if (-not (Test-Path $sourceDir)) {
    Write-Err "找不到 $sourceDir"
    exit 1
}

# ---------- 准备输出目录 ----------
if ($PSCmdlet.ShouldProcess($OutputDir, "创建输出目录")) {
    if (-not (Test-Path $OutputDir)) {
        New-Item -ItemType Directory -Path $OutputDir -Force | Out-Null
    }
}

# ---------- 生成时间戳 ----------
$timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
$mode = if ($Full) { "full" } else { "memory" }
$zipName = "minimax-${mode}-${timestamp}.zip"
$zipPath = Join-Path $OutputDir $zipName

# ---------- 预览 ----------
$sourceSize = (Get-ChildItem $sourceDir -Recurse -File -ErrorAction SilentlyContinue |
    Measure-Object -Property Length -Sum).Sum
$sourceSizeMB = [math]::Round($sourceSize / 1MB, 2)
$fileCount = (Get-ChildItem $sourceDir -Recurse -File -ErrorAction SilentlyContinue).Count

Write-Step "源目录: $sourceDir"
Write-Step "打包内容: $fileCount 个文件，共 $sourceSizeMB MB"
Write-Step "输出: $zipPath"
Write-Host ""

if (-not $PSCmdlet.ShouldProcess("$fileCount 文件 → $zipPath", "打包")) {
    Write-Warn "WhatIf: 没动任何东西"
    exit 0
}

# ---------- 实际打包 ----------
try {
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    Add-Type -AssemblyName System.IO.Compression
    if (Test-Path $zipPath) { Remove-Item $zipPath -Force }

    $zip = [System.IO.Compression.ZipFile]::Open(
        $zipPath,
        [System.IO.Compression.ZipArchiveMode]::Create
    )

    $count = 0
    $skipped = 0
    $files = Get-ChildItem $sourceDir -Recurse -File -Force -ErrorAction SilentlyContinue
    foreach ($file in $files) {
        $relPath = $file.FullName.Substring($sourceDir.Length + 1) -replace '\\', '/'
        try {
            $stream = [System.IO.File]::OpenRead($file.FullName)
            try {
                $entry = $zip.CreateEntry($relPath, [System.IO.Compression.CompressionLevel]::Optimal)
                $writer = $entry.Open()
                $stream.CopyTo($writer)
                $writer.Dispose()
            } finally {
                $stream.Dispose()
            }
            $count++
            if ($count % 50 -eq 0) { Write-Host "." -NoNewline -ForegroundColor DarkGray }
        } catch {
            $skipped++
            Write-Warn "  跳过（被锁）: $($file.FullName.Replace($sourceDir, ''))"
        }
    }
    $zip.Dispose()
    Write-Host ""
}
catch {
    Write-Err "打包失败: $_"
    if ($zip) { $zip.Dispose() }
    if (Test-Path $zipPath) { Remove-Item $zipPath -Force }
    exit 1
}

if ($skipped -gt 0) {
    Write-Warn "跳过 $skipped 个被锁文件（通常是 Mavis 自己用的 sqlite.db）"
}

# ---------- 验证 ----------
$zipSize = (Get-Item $zipPath).Length
$zipSizeMB = [math]::Round($zipSize / 1MB, 2)

Write-Ok "打包完成: $zipPath ($zipSizeMB MB)"

# ---------- 清理旧备份（保留最近 5 个） ----------
$oldZips = Get-ChildItem $OutputDir -Filter "minimax-${mode}-*.zip" |
    Sort-Object CreationTime -Descending |
    Select-Object -Skip 5
$oldCount = $oldZips.Count
if ($oldCount -gt 0) {
    $actionMsg = "Clean " + $oldCount + " old backups"
    if ($PSCmdlet.ShouldProcess("cleanup", $actionMsg)) {
        $oldZips | Remove-Item -Force
        Write-Ok ("已清理 " + $oldCount + " 个旧备份，保留最近 5 个")
    }
}

# ---------- 下一步提示 ----------
Write-Host ""
Write-Step "下一步："
Write-Host "  1. 把 G 盘（或 OutputDir 指定的目录）拷到新机器" -ForegroundColor White
Write-Host "  2. 在新机器上跑：Expand-Archive '$zipName' -DestinationPath \$env:USERPROFILE\.minimax\ -Force" -ForegroundColor White
Write-Host "  3. 登 MiniMax，跟 Mavis 说：'我搬了 G 盘到新机器，帮我重读项目'" -ForegroundColor White

exit 0
