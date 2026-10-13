# package.ps1 — 打包整个项目到 zip（搬家用）
#
# 用途：把 D:\minimax-workspace\projects\transfer-20260901\agent-assist 打包成单个 zip，排除 .git、__pycache__、.env 等
# 默认输出：和项目同级的 .package\agent-assist-<时间戳>.zip
#
# 用法：
#   .\scripts\package.ps1                    # 标准打包（不含 .env）
#   .\scripts\package.ps1 -IncludeEnv        # 含 .env（**注意 API key 暴露**）
#   .\scripts\package.ps1 -ExcludeSitePackages  # 不含 .site-packages/（自己重 pip 装）
#   .\scripts\package.ps1 -OutputDir D:\bak  # 自定义输出目录
#   .\scripts\package.ps1 -WhatIf            # 预览

[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [string]$ProjectDir = "D:\minimax-workspace\projects\transfer-20260901\agent-assist",
    [string]$OutputDir = "",
    [switch]$IncludeEnv,
    [switch]$ExcludeSitePackages
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

# ---------- 颜色 ----------
function Write-Step { param($msg) Write-Host "==> $msg" -ForegroundColor Cyan }
function Write-Ok   { param($msg) Write-Host "✓  $msg" -ForegroundColor Green }
function Write-Warn { param($msg) Write-Host "⚠  $msg" -ForegroundColor Yellow }
function Write-Err  { param($msg) Write-Host "✗  $msg" -ForegroundColor Red }

# ---------- 前置检查 ----------
if (-not (Test-Path $ProjectDir)) {
    Write-Err "找不到项目目录: $ProjectDir"
    exit 1
}

if (-not $OutputDir) {
    $OutputDir = Join-Path (Split-Path $ProjectDir -Parent) ".package"
}

# ---------- 排除规则 ----------
$excludePatterns = @(
    '__pycache__',
    '*.pyc',
    '*.pyo',
    '.pytest_cache',
    '.mypy_cache',
    '.ruff_cache',
    'node_modules',
    '.venv',
    'dist',
    'build',
    '*.egg-info',
    'backend.log',
    '*.log',
    '.migration',
    '.package'
)

if (-not $IncludeEnv) {
    $excludePatterns += '.env'
    Write-Warn ".env 已排除（用 -IncludeEnv 才打包，注意 API key 暴露）"
}
if ($ExcludeSitePackages) {
    $excludePatterns += '.site-packages'
    Write-Warn ".site-packages/ 已排除（用 pip 重装依赖）"
}

# ---------- 计算预估大小 ----------
Write-Step "扫描 $ProjectDir ..."
$allFiles = Get-ChildItem $ProjectDir -Recurse -File -Force -ErrorAction SilentlyContinue
$totalSize = ($allFiles | Measure-Object -Property Length -Sum).Sum
$totalSizeMB = [math]::Round($totalSize / 1MB, 2)

$excludeRules = ($excludePatterns | ForEach-Object { [regex]::Escape($_) }) -join "|"
$includedFiles = $allFiles | Where-Object {
    $rel = $_.FullName.Substring($ProjectDir.Length + 1)
    -not ($rel -match $excludeRules)
}
$includedSize = ($includedFiles | Measure-Object -Property Length -Sum).Sum
$includedSizeMB = [math]::Round($includedSize / 1MB, 2)
$excludedCount = $allFiles.Count - $includedFiles.Count

Write-Ok "总文件: $($allFiles.Count) 个 ($totalSizeMB MB)"
Write-Ok "打包:   $($includedFiles.Count) 个 ($includedSizeMB MB)"
Write-Ok "排除:   $excludedCount 个（$($excludePatterns -join ', ')）"
Write-Host ""

# ---------- 准备输出 ----------
if ($PSCmdlet.ShouldProcess($OutputDir, "创建输出目录")) {
    if (-not (Test-Path $OutputDir)) {
        New-Item -ItemType Directory -Path $OutputDir -Force | Out-Null
    }
}

$timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
$projectName = Split-Path $ProjectDir -Leaf
$zipName = "${projectName}-${timestamp}.zip"
$zipPath = Join-Path $OutputDir $zipName

Write-Step "输出: $zipPath"
Write-Host ""

if (-not $PSCmdlet.ShouldProcess("$($includedFiles.Count) 文件 → $zipPath", "打包")) {
    Write-Warn "WhatIf: 没动任何东西"
    exit 0
}

# ---------- 打包 ----------
try {
    # PS 5.1 (.NET Framework 4.x): ZipArchiveMode 在 System.IO.Compression，ZipFileExtensions 在 FileSystem
    Add-Type -AssemblyName "System.IO.Compression"
    Add-Type -AssemblyName "System.IO.Compression.FileSystem"
    if (Test-Path $zipPath) { Remove-Item $zipPath -Force }

    # 用 enum 字符串绕过类型加载
    $archive = [System.IO.Compression.ZipFile]::Open(
        $zipPath,
        [System.IO.Compression.ZipArchiveMode]::Create
    )

    $count = 0
    foreach ($file in $includedFiles) {
        $relPath = $file.FullName.Substring($ProjectDir.Length + 1)
        $relPath = $relPath -replace '\\', '/'

        try {
            [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile(
                $archive,
                $file.FullName,
                $relPath,
                [System.IO.Compression.CompressionLevel]::Optimal
            ) | Out-Null
            $count++
            if ($count % 100 -eq 0) { Write-Host "." -NoNewline -ForegroundColor DarkGray }
        } catch {
            Write-Warn "  跳过（被锁）: $relPath"
        }
    }
    $archive.Dispose()
    Write-Host ""
}
catch {
    Write-Err "打包失败: $_"
    if ($archive) { $archive.Dispose() }
    if (Test-Path $zipPath) { Remove-Item $zipPath -Force }
    exit 1
}

# ---------- 验证 zip 完整性 ----------
Write-Step "验证 zip 完整性..."
try {
    $testZip = [System.IO.Compression.ZipFile]::OpenRead($zipPath)
    $entryCount = $testZip.Entries.Count
    $testZip.Dispose()
}
catch {
    Write-Err "zip 文件损坏: $_"
    exit 1
}

$zipSize = (Get-Item $zipPath).Length
$zipSizeMB = [math]::Round($zipSize / 1MB, 2)
$ratio = [math]::Round(($zipSize / $includedSize) * 100, 1)

Write-Ok "打包完成: $zipPath"
Write-Ok "  大小:     $zipSizeMB MB（压缩率 $ratio%）"
Write-Ok "  文件数:   $entryCount"
Write-Host ""

# ---------- 下一步 ----------
Write-Step "下一步："
Write-Host "  1. 把 $zipPath 拷到新机器的 G 盘对应位置" -ForegroundColor White
Write-Host "  2. 解压：Expand-Archive '$zipName' -DestinationPath D:\minimax-workspace\projects\transfer-20260901\agent-assist\" -ForegroundColor White
Write-Host "  3. 跑 MIGRATION.md 的'第 4 步：健康检查'" -ForegroundColor White

exit 0
