# check.ps1 — 启动前健康检查
#
# 用途：检查环境是否齐全——Python、依赖、PG、4 张表都在
# 任何一个 ✗ 都阻止启动（退出码 1）
#
# 用法：
#   .\scripts\check.ps1
#   .\scripts\check.ps1 -ProjectDir D:\minimax-workspace\projects\transfer-20260901\agent-assist

[CmdletBinding()]
param(
    [string]$ProjectDir = "D:\minimax-workspace\projects\transfer-20260901\agent-assist",
    [string]$PyExec = "py"
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

# ---------- 颜色 ----------
function Write-Step { param($msg) Write-Host "==> $msg" -ForegroundColor Cyan }
function Write-Ok   { param($msg) Write-Host "✓  $msg" -ForegroundColor Green }
function Write-Warn { param($msg) Write-Host "⚠  $msg" -ForegroundColor Yellow }
function Write-Err  { param($msg) Write-Host "✗  $msg" -ForegroundColor Red }

$failCount = 0
$warnCount = 0

function Assert-Ok { param($cond, $okMsg, $errMsg)
    if ($cond) {
        Write-Ok $okMsg
    } else {
        Write-Err $errMsg
        $script:failCount++
    }
}

function Assert-Warn { param($cond, $okMsg, $warnMsg)
    if ($cond) {
        Write-Ok $okMsg
    } else {
        Write-Warn $warnMsg
        $script:warnCount++
    }
}

Write-Step "智能坐席辅助系统 — 启动前健康检查"
Write-Step "项目目录: $ProjectDir"
Write-Host ""

# ---------- 1. Python ----------
Write-Step "[1/5] Python 解释器"

# 探测 Python 路径
$pyCandidates = @(
    $PyExec,
    "py",
    "python",
    "python3",
    "C:\Program Files\LibreOffice\program\python.exe",
    "C:\Python312\python.exe",
    "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"
)

$pyFound = $null
foreach ($candidate in $pyCandidates) {
    if ($candidate -eq "py" -or $candidate -eq "python" -or $candidate -eq "python3") {
        # 试命令行
        try {
            $ver = & $candidate --version 2>&1
            if ($ver -match "Python 3\.") {
                $pyFound = $candidate
                $pyVer = $ver
                break
            }
        } catch {}
    } elseif (Test-Path $candidate) {
        try {
            $ver = & $candidate --version 2>&1
            if ($ver -match "Python 3\.") {
                $pyFound = $candidate
                $pyVer = $ver
                break
            }
        } catch {}
    }
}

if ($pyFound) {
    Write-Ok "Python 可执行: $pyFound"
    if ($pyVer -match "Python 3\.12\.") {
        Write-Ok "  版本正确: $pyVer"
    } elseif ($pyVer -match "Python 3\.") {
        Write-Warn "  版本不是 3.12.x: $pyVer（理论兼容，但建议装 3.12）"
        $warnCount++
    } else {
        Write-Warn "  版本异常: $pyVer"
        $warnCount++
    }
} else {
    Write-Err "找不到 Python 3.x — 试过的路径: $($pyCandidates -join ', ')"
    Write-Err "  解决：装 Python 3.12.x 并加 PATH，或用 -PyExec 指定路径"
    $failCount++
}
Write-Host ""

# ---------- 2. .site-packages ----------
Write-Step "[2/5] Python 依赖"
$sitePackages = Join-Path $ProjectDir ".site-packages"
if (Test-Path $sitePackages) {
    $pkgCount = (Get-ChildItem $sitePackages -Directory -ErrorAction SilentlyContinue).Count
    if ($pkgCount -gt 50) {
        Write-Ok ".site-packages 完整（$pkgCount 个包目录）"
    } else {
        Write-Warn ".site-packages 偏少（$pkgCount 个），可能漏装了"
        $warnCount++
    }

    # 关键包检查
    $critical = @("fastapi", "uvicorn", "sqlalchemy", "asyncpg", "dashscope", "pytest", "pydantic")
    foreach ($pkg in $critical) {
        $pkgDir = Join-Path $sitePackages $pkg
        $pkgDirAlt = Join-Path $sitePackages ($pkg -replace '\.', '_')  # pydantic -> pydantic (no change) or other
        if ((Test-Path $pkgDir) -or (Test-Path $pkgDirAlt)) {
            # ok
        } else {
            Write-Warn "缺关键包: $pkg"
            $warnCount++
        }
    }
} else {
    Write-Err ".site-packages 不存在: $sitePackages"
    $failCount++
}
Write-Host ""

# ---------- 3. .env ----------
Write-Step "[3/5] .env 配置"
$envPath = Join-Path $ProjectDir "backend\.env"
if (Test-Path $envPath) {
    Write-Ok ".env 存在: $envPath"
    $envContent = Get-Content $envPath -Raw -Encoding UTF8

    $requiredKeys = @("DASHSCOPE_API_KEY", "BAILIAN_WORKSPACE_ID", "DB_HOST", "DB_NAME")
    foreach ($key in $requiredKeys) {
        if ($envContent -match "(?m)^$key\s*=\s*(.+)$") {
            $val = $matches[1].Trim()
            if ($val -and $val -ne '""' -and $val -notmatch "^#") {
                if ($key -eq "DASHSCOPE_API_KEY" -and $val.Length -lt 20) {
                    Write-Warn "$key 看起来太短（$($val.Length) 字符），确认填的是完整 key"
                    $warnCount++
                } else {
                    Write-Ok "  $key 已填"
                }
            } else {
                Write-Warn "$key 为空"
                $warnCount++
            }
        } else {
            Write-Warn "  缺字段: $key"
            $warnCount++
        }
    }
} else {
    Write-Err ".env 不存在: $envPath（从 .env.example 复制一份）"
    $failCount++
}
Write-Host ""

# ---------- 4. PostgreSQL ----------
Write-Step "[4/5] PostgreSQL 16"
$pgService = Get-Service -Name "postgresql-x64-16" -ErrorAction SilentlyContinue
if ($pgService) {
    if ($pgService.Status -eq "Running") {
        Write-Ok "postgresql-x64-16 服务运行中"
    } else {
        Write-Err "postgresql-x64-16 状态: $($pgService.Status) — Start-Service postgresql-x64-16"
        $failCount++
    }
} else {
    Write-Warn "找不到 postgresql-x64-16 服务（可能装在不同名字或没注册）"
    $warnCount++

    # 试试直接连
    try {
        $testResult = & $PyExec -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1', 5432)); s.close(); print('OK')" 2>&1
        if ($testResult -match "OK") {
            Write-Ok "127.0.0.1:5432 端口可达（服务可能装在别的名字）"
        } else {
            Write-Err "127.0.0.1:5432 不可达"
            $failCount++
        }
    } catch {
        Write-Err "127.0.0.1:5432 不可达"
        $failCount++
    }
}
Write-Host ""

# ---------- 5. 4 张表 ----------
Write-Step "[5/5] 数据库表"
if ($failCount -eq 0) {
    try {
        # 读 .env 拿连接信息
        $envContent = Get-Content $envPath -Raw -Encoding UTF8
        $pgHost = if ($envContent -match "(?im)^DB_HOST\s*=\s*(.+)$")     { $matches[1].Trim() } else { "127.0.0.1" }
        $pgPort = if ($envContent -match "(?im)^DB_PORT\s*=\s*(.+)$")     { $matches[1].Trim() } else { "5432" }
        $pgUser = if ($envContent -match "(?im)^DB_USER\s*=\s*(.+)$")     { $matches[1].Trim() } else { "postgres" }
        $pgDb   = if ($envContent -match "(?im)^DB_NAME\s*=\s*(.+)$")     { $matches[1].Trim() } else { "agent_assist" }

        $pgPass = if ($envContent -match "(?im)^DB_PASSWORD\s*=\s*(.+)$") { $matches[1].Trim() } else { "" }

        # 用环境变量传 + 临时文件跑 Python（避免 PS heredoc 嵌套引号问题）
        $env:PG_HOST = $pgHost
        $env:PG_PORT = $pgPort
        $env:PG_USER = $pgUser
        $env:PG_DB = $pgDb
        $env:PG_PASSWORD = $pgPass

        $tmpPy = Join-Path $env:TEMP "check_tables_$([guid]::NewGuid().ToString('N')).py"
        @"
import os, asyncio
import asyncpg

async def main():
    conn = await asyncpg.connect(
        host=os.environ['PG_HOST'],
        port=int(os.environ['PG_PORT']),
        user=os.environ['PG_USER'],
        password=os.environ['PG_PASSWORD'],
        database=os.environ['PG_DB'],
    )
    rows = await conn.fetch("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename")
    await conn.close()
    for r in rows:
        print(r['tablename'])

asyncio.run(main())
"@ | Out-File -FilePath $tmpPy -Encoding UTF8

        $tables = & $pyFound -X utf8 $tmpPy 2>&1
        Remove-Item $tmpPy -ErrorAction SilentlyContinue

        # 清理环境变量（避免污染当前 shell）
        Remove-Item Env:PG_HOST -ErrorAction SilentlyContinue
        Remove-Item Env:PG_PORT -ErrorAction SilentlyContinue
        Remove-Item Env:PG_USER -ErrorAction SilentlyContinue
        Remove-Item Env:PG_DB -ErrorAction SilentlyContinue
        Remove-Item Env:PG_PASSWORD -ErrorAction SilentlyContinue

        $requiredTables = @("assistant_session", "assistant_interaction_log", "assistant_summary", "task_record")
        $foundTables = @()
        $tables | ForEach-Object { if ($_ -match "^\w+$") { $foundTables += $_ } }

        foreach ($req in $requiredTables) {
            if ($foundTables -contains $req) {
                Write-Ok "  表存在: $req"
            } else {
                Write-Err "  表缺失: $req（跑 backend/scripts/init_db.sql）"
                $failCount++
            }
        }
    } catch {
        $msg = $_.Exception.Message
        Write-Warn "无法连接 PG 验证表结构: $msg"
        $warnCount++
    }
} else {
    Write-Warn "跳过表检查（前置检查失败）"
}
Write-Host ""

# ---------- 总结 ----------
Write-Step "========================================"
if ($failCount -eq 0 -and $warnCount -eq 0) {
    Write-Ok "全部通过 — 可以启动了：.\scripts\run.ps1"
    exit 0
} elseif ($failCount -eq 0) {
    Write-Warn "$warnCount 个警告 — 大概率能启动，但有 caveat"
    Write-Host "    建议：.\scripts\run.ps1" -ForegroundColor Yellow
    exit 0
} else {
    Write-Err "$failCount 个错误 + $warnCount 个警告 — 不要启动，看 MIGRATION.md 排错"
    exit 1
}
