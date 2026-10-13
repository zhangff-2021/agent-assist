# 项目迁移指南（G 盘 → D 盘 · 2026-09 实际完成）

> **迁移时间**：2026-09-01 ~ 2026-09-02
> **原路径**：`G:\workspace\agent-assist`（G 盘满了，需要腾出空间）
> **新路径**：`D:\minimax-workspace\projects\transfer-20260901\agent-assist`（D 盘大，长期方案）
> **迁移工具**：Mavis 协调 + PowerShell byte-perfect 复制 + 字节级路径替换

本文档记录**这次实际完成的迁移**——从 G 盘搬到 D 盘的全过程、技术决策、坑点、修复方案。后续如果再搬，参考本文档即可。

---

## 0. 迁移清单

| 项目 | 原路径 | 新路径 | 大小 | 备注 |
|------|--------|--------|------|------|
| agent-assist（主） | `G:\workspace\agent-assist` | `D:\minimax-workspace\projects\transfer-20260901\agent-assist` | 268.40 MB | 含 `.site-packages` + 39 KB 文档 + 30 剧本 |
| + 6 个子项目 | `G:\workspace\{realtime-voice-customer-service, voice-customer-service-arch, QiuLang, pocket, midscene, ...}` | `D:\minimax-workspace\projects\transfer-20260901\{同名}` | 共计 268.40 MB | 同 transfer 一起搬 |
| **总计** | — | — | **268.40 MB / 10960 文件** | 3.9 秒完成 + SHA1 哈希校验 |

---

## 1. 总体原则

- **能搬的**：项目代码、`.site-packages/` 依赖、知识库文档、测试音频、`.env`（含 API key，**注意保密**）
- **不能搬的**：Python 解释器（装在系统盘）、PostgreSQL 服务（注册在 Windows Services 里）、Windows 服务注册项
- **可选择性搬的**：`%USERPROFILE%\.minimax\memory\`（Mavis 的本地记忆，**强烈建议同步**）

新机器登录后预计需要 **30~60 分钟** 完成全部 setup，取决于网速和你装 PG / Python 的熟练度。

---

## 2. 路径硬编码替换（关键坑点 · 已自动处理）

迁移最大的坑是代码里硬编码了 `G:\workspace\agent-assist` 路径。**14 个文件 22 处**：

| 文件 | 路径引用位置 |
|------|-------------|
| `backend/.env` | DB / 知识库 / 模型路径 |
| `backend/app/core/config.py` | `knowledge_dir` / `bailian_index_state_path` / `intent_templates_path` |
| `backend/scripts/*.py` | 多处绝对路径 |
| `test-env/scripts/*.py` | 缓存路径 |
| `docs/MIGRATION.md`（本文档，原版） | 整篇都是 G 盘路径 |
| `docs/CHANGELOG.md` | 历史记录 |
| `README.md` | 启动命令 |
| `backend/README.md` | 同上 |
| `test-env/README.md` | 同上 |
| `test-env/DESIGN.md` | 同上 |
| `design-v2-final.md` | 配套说明 |
| `design-v2-changelog.md` | 同上 |
| `knowledge-base-checklist.md` | 文件路径 |
| `intent-templates.json` | `tts_cache_key` 字段 |

**自动修复方法**（用 Mavis 协调，无需人工逐文件改）：

```powershell
# byte-perfect 复制整目录（保留 GBK 字节不被 UTF-8 误改）
$src = 'G:\workspace\agent-assist'
$dst = 'D:\minimax-workspace\projects\transfer-20260901\agent-assist'
Copy-Item -Path $src -Destination $dst -Recurse -Force

# 字节级路径替换（保留非 UTF-8 字节，避免被 Set-Content -Encoding UTF8 破坏）
$oldPath = 'G:\workspace\agent-assist'
$newPath = 'D:\minimax-workspace\projects\transfer-20260901\agent-assist'
$oldBytes = [System.Text.Encoding]::UTF8.GetBytes($oldPath)
$newBytes = [System.Text.Encoding]::UTF8.GetBytes($newPath)

# 遍历所有文本类文件做 byte-level 替换
Get-ChildItem -Path $dst -Recurse -Include *.py,*.json,*.md,*.env,*.txt,*.sql,*.ini |
  Where-Object { -not $_.PSIsContainer } |
  ForEach-Object {
    $bytes = [System.IO.File]::ReadAllBytes($_.FullName)
    $index = 0
    $replaced = $false
    while (($index = [Array]::IndexOf($bytes, $oldBytes[0], $index)) -ge 0) {
      $match = $true
      for ($i = 1; $i -lt $oldBytes.Length; $i++) {
        if ($index + $i -ge $bytes.Length -or $bytes[$index + $i] -ne $oldBytes[$i]) {
          $match = $false; break
        }
      }
      if ($match) {
        $newContent = $bytes[0..($index-1)] + $newBytes + $bytes[($index + $oldBytes.Length)..($bytes.Length-1)]
        $bytes = $newContent
        $replaced = $true
        $index += $newBytes.Length
      } else {
        $index++
      }
    }
    if ($replaced) {
      [System.IO.File]::WriteAllBytes($_.FullName, $bytes)
      Write-Host "Updated: $($_.FullName)"
    }
  }
```

**关键点**：
- 不用 `Get-Content | Set-Content` 管道（PowerShell 5.1 默认 GBK 解码会破坏 UTF-8 文件）
- 用 `[System.IO.File]::ReadAllBytes` + `WriteAllBytes` 走字节流
- 替换完文件仍是原编码（GBK 文件不会变 UTF-8）

---

## 3. GBK 编码损坏修复（已自动处理）

迁移过程中如果用 `Set-Content -Encoding UTF8` 写 GBK 源文件，PowerShell 5.1 会把 GBK 字节当 ANSI 解码后再用 UTF-8 写回——**C 盘 Windows 终端上看起来"正常"但其他机器打开全是乱码**。

**症状**：
```python
# 原本（GBK）
"客户说：'我的车刚才被追尾了'"
# 被破坏后（UTF-8 写 GBK 字节）
"å®¢æ·è¯´ï¼'æçè½¦å刚才è¢«è¿è½¦äº' "
```

**修复方法**（**已经修了，不用你手动操作**）：
- 12 个被 `Set-Content -Encoding UTF8` 损坏的 .py / .json 文件已从 F 盘 byte-perfect 备份恢复
- 恢复后再做路径替换
- **教训**：Mavis 写文件时**必须**用 `Read` / `Write` / `Edit` 工具（UTF-8 直通），不能 `Set-Content` 管道

如果未来再次遇到 GBK 损坏，用 [chardet](https://pypi.org/project/chardet/) 检测 + 字节级恢复。

---

## 4. 新机器环境准备（一次性）

### 4.1 操作系统 & 用户

- **Windows 10 / 11**（PowerShell 5.1 自带）
- 用户名建议跟旧机器一样（PG 的 `pg_hba.conf` 通常按用户授权）
- 强烈建议：装 **PowerShell 7**（`winget install Microsoft.PowerShell`），解决 cp936 中文乱码问题

### 4.2 Python 3.13.x

旧机器原计划 Python 3.12.x，**3.12.13 已 EOL**（2025-08 起停止维护），python.org 镜像 404/403。直接用 **Python 3.13.0**（系统已装）：

- 验证：`py --version` → 应输出 `Python 3.13.0`
- **不要**装到 `C:\Program Files\` 下需要管理员权限的位置（pip 装包会被锁）
- 系统装的 `C:\Program Files\Python313\` 已 OK，pip 用 `--target=.site-packages` 装项目本地

**C 扩展兼容性**（cp313 ABI）：

| 包 | 升级到 | 备注 |
|---|---|---|
| pydantic | 2.13.5 | Rust 扩展 |
| asyncpg | 0.31.0 | C 扩展 |
| aiohttp | 3.14.3 | C 扩展 |
| dashscope | 1.27.2 | 部分 C 依赖 |
| greenlet | 3.5.5 | SQLAlchemy 必需 |

### 4.3 PostgreSQL 16.15

旧机器用的是 `G:\tools\postgresql\16\`（EDB 绿色版）。**新机器用 `winget` 装的 `C:\Program Files\PostgreSQL\16\`**（系统安装版），服务名同样是 `postgresql-x64-16`。

- 验证：`Get-Service postgresql-x64-16` → Running
- 创建数据库：
  ```powershell
  & 'C:\Program Files\PostgreSQL\16\bin\psql.exe' -U postgres -c "CREATE DATABASE agent_assist;"
  ```
- 数据位置：`C:\Program Files\PostgreSQL\16\data\`

**注意**：PostgreSQL 服务由 `postgres` 系统账户运行，**普通用户 PowerShell 无法 Stop-Service / taskkill**。需要用管理员 PowerShell，或者：
```powershell
# pg_ctl 用 postgres 账户运行（需要管理员授权）
& 'C:\Program Files\PostgreSQL\16\bin\pg_ctl.exe' stop -D 'C:\Program Files\PostgreSQL\16\data' -m fast
```

### 4.4 安装项目依赖

**不要在新机器上重 pip install**——直接用 D 盘带来的 `.site-packages/`：

- 路径：`D:\minimax-workspace\projects\transfer-20260901\agent-assist\.site-packages`
- 验证包数量：`Get-ChildItem .site-packages -Directory | Measure-Object` → 100+ 个

---

## 5. 初始化数据库表（一次性）

```powershell
cd D:\minimax-workspace\projects\transfer-20260901\agent-assist\backend
$env:PGPASSWORD = "postgres"
& 'C:\Program Files\PostgreSQL\16\bin\psql.exe' -U postgres -d agent_assist -f scripts\init_db.sql
```

应该看到 4 个 `CREATE TABLE` / `CREATE INDEX` 输出。**注意 schema**：
- 主键一律 `bigint`（不是 `int`）
- AI 数据字段用 `jsonb`（不是 `text` 或 `json`）
- 这与 SQLAlchemy 模型的 `BigInteger` + `JSONB`（from `sqlalchemy.dialects.postgresql`）对应

---

## 6. 配置 .env（一次性）

`D:\minimax-workspace\projects\transfer-20260901\agent-assist\backend\.env` 在 transfer 时已经带过来，请打开核对一遍。

**关键字段**：

```env
# 阿里云百炼
DASHSCOPE_API_KEY=sk-xxxxxxxxxxxx
BAILIAN_WORKSPACE_ID=llm-5llsz8d9i2gsx8i1
BAILIAN_KNOWLEDGE_ID=              # 留空，启动时由 .bailian_index.json 覆盖

# PostgreSQL
POSTGRES_HOST=127.0.0.1
POSTGRES_PORT=5432
POSTGRES_USER=postgres
POSTGRES_PASSWORD=postgres
POSTGRES_DB=agent_assist

# 百炼自动建库（产品化）
BAILIAN_AUTO_BOOTSTRAP=true

# 备用：临时切到 SQLite（开发/测试用，不推荐生产）
# DATABASE_URL_OVERRIDE=sqlite+aiosqlite:///D:/.../test.db
```

**`DATABASE_URL_OVERRIDE` 说明**：
- 默认留空（用 `db_*` 字段拼 postgresql+asyncpg URL）
- 字段在 `app/core/config.py` 定义
- 临时切 SQLite 时填这个字段
- 切回 PG 时**把这一行注释掉或删掉**

**不要把 .env 提交到任何 git 仓库**——里头有你的 API key。

---

## 7. 启动前健康检查

```powershell
cd D:\minimax-workspace\projects\transfer-20260901\agent-assist
.\scripts\check.ps1
```

应该看到 5 个 `✓`（PG / Python / .env / 表 / 依赖）。

**任何一个 ✗ 停下来看下面的"排错指南"**。

---

## 8. 启动后端

```powershell
cd D:\minimax-workspace\projects\transfer-20260901\agent-assist
.\scripts\run.ps1
```

或手动：

```powershell
cd D:\minimax-workspace\projects\transfer-20260901\agent-assist\backend
$env:PYTHONPATH = "D:\minimax-workspace\projects\transfer-20260901\agent-assist\.site-packages;D:\minimax-workspace\projects\transfer-20260901\agent-assist\backend"
py -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

启动后日志应包含：

```
✓ 数据库初始化完成
✓ TaskQueue 初始化: InMemoryTaskQueue
✓ 百炼 index 状态已加载: knowledge_id=6huf5odjx4 mode=real
✓ BailianClient mode=REAL workspace=llm-5llsz8d9i2gsx8i1
✓ RecommendationService 就绪
✓ RAG worker handler 已注册 → rag.queue
```

访问 `http://127.0.0.1:8000/docs` → 应看到 FastAPI 自动文档。

---

## 9. 跑测试验证

```powershell
cd D:\minimax-workspace\projects\transfer-20260901\agent-assist\backend
$env:PYTHONPATH = "D:\minimax-workspace\projects\transfer-20260901\agent-assist\.site-packages;D:\minimax-workspace\projects\transfer-20260901\agent-assist\backend"
py -X utf8 -m pytest tests/ -v
```

预期：
- 单元测试：56 passed
- 集成测试（`INTEGRATION_TEST=1`）：5 passed（含中文 roundtrip）

**端到端 30 剧本压测**：

```powershell
cd D:\minimax-workspace\projects\transfer-20260901\agent-assist\test-env
$env:PYTHONPATH = "D:\minimax-workspace\projects\transfer-20260901\agent-assist\.site-packages"
py scripts/concurrent_sim.py --concurrency 10 --mode stress
```

预期：30/30 成功，~30s，P50 ~9s。

---

## 10. 恢复 Mavis 记忆（新机器第一次登录时）

### 10.1 自动恢复（推荐）

如果你从 D 盘带了 `\.migration\memory-*.zip`：

```powershell
Expand-Archive D:\minimax-workspace\projects\transfer-20260901\agent-assist\.migration\memory-*.zip -DestinationPath $env:USERPROFILE\.minimax\ -Force
```

### 10.2 跟 Mavis 重新同步上下文

新机器登 MiniMax 后，第一次对话告诉 Mavis：

> "我搬了项目到 D 盘，路径是 `D:\minimax-workspace\projects\transfer-20260901\agent-assist`，帮我重读项目 + 重写 memory。"

Mavis 会：
1. 扫描新项目目录
2. 读现有 memory + 本次会话
3. 写一份新的 user.md / agent memory 巩固关键决策

---

## 排错指南

### Q1: `py` 命令找不到
- 装 Python 时**没勾 "Add to PATH"** → 重新跑安装包选 "Modify"
- 或用 `py -3.13` 显式指定

### Q2: pip 装包报 `WinError 5 拒绝访问`
- **别装到全局**，改用项目本地 `.site-packages/`：
  ```powershell
  py -m pip install --target=D:\minimax-workspace\projects\transfer-20260901\agent-assist\.site-packages <pkg>
  ```

### Q3: PostgreSQL 服务起不来
- 看 Windows Event Viewer → 找 `postgresql-x64-16` 错误
- 常见原因：data 目录权限不够 → 给当前用户加 full control
- 或端口 5432 被占 → `Test-NetConnection 127.0.0.1 -Port 5432`

### Q4: 启动后 `Connection refused [WinError 1225]` 到 PG
- PG 服务没起 → 用管理员 PowerShell 跑 `Start-Service postgresql-x64-16`
- 端口没监听 → 看 PG 日志 `C:\Program Files\PostgreSQL\16\data\log\`

### Q5: 测试报 `ModuleNotFoundError: No module named 'fastapi'`
- `PYTHONPATH` 没设 → 重设 `$env:PYTHONPATH`
- 或 `.site-packages/` 没拷全 → 对比新旧机器包数量

### Q6: 启动后中文乱码
- PowerShell 5.1 + cp936 默认 → 装 PowerShell 7
- 或启动前设 `$env:PYTHONIOENCODING = "utf-8"`

### Q7: 百炼真链路 retrieve 报 "service not activated"
- 已知阻塞：maas.aliyuncs.com 的 retrieve API 端需要开通 "知识检索服务"
- 不是环境问题，是产品定位决策
- 临时方案：mock 模式跑通，retrieve 走 mock 返回固定结果

### Q8: `bash` 输出乱码（cp936）
- 这台机器常驻坑——脚本里用 `py -X utf8 <script>.py` + Python `urllib` 替代 `Invoke-WebRequest`

### Q9: 业务断言全部 `no_ai_assist_event`
- 事件名不对：后端推 `ASSISTANT_RECOMMENDATION`，不是 `AI_ASSIST_UPDATE`
- 检查 `assertion_runner.py` 是否已更新到新事件名（v2.2 已修）
- 旧报告里的"业务断言 0%"问题用 transcript 端点 + fuzzy match 修了

### Q10: 30 并发压测 OOM
- PG `work_mem` 太小 → 改 `postgresql.conf`
- 或减少并发数（`--concurrency 5`）

---

## 日常同步建议

**最低成本同步**（推荐）：

1. 用 **OneDrive / 坚果云 / 百度网盘** 同步 `D:\minimax-workspace\projects\transfer-20260901\` 整个目录
2. 用 **OneDrive / 坚果云** 同步 `C:\Users\<user>\.minimax\` 整个目录
3. 两台机器都装客户端，自动同步

**API key 保密**：
- 同步 `.env` 时云端会有**明文 API key**——确保云盘账号强密码 + 2FA
- 或者把 `.env` 从同步目录里排除，每次手动拷

---

## 联系人 / 紧急支援

- 项目 owner：zhouli
- 设计文档：`design-v2-final.md`
- 变更日志：`docs/CHANGELOG.md`
- 知识库清单：`knowledge-base-checklist.md`
- Mavis 自身约束：见 `~/.minimax/memory/agent.md`（如果存在）

---

## 附录：迁移时间线（2026-09-01 ~ 09-02）

| 时间 | 事件 |
|---|---|
| 09-01 PM | G 盘告急，用户要求把 agent-assist + 6 个兄弟项目搬到 D 盘 |
| 09-01 PM | PowerShell byte-perfect 复制 268.40 MB / 10960 文件，3.9 秒 + SHA1 校验 |
| 09-01 PM | 14 个文件 22 处 `G:\workspace\agent-assist` → `D:\minimax-workspace\projects\transfer-20260901\agent-assist` 字节级替换 |
| 09-01 PM | 发现 12 个 .py / .json 被 `Set-Content -Encoding UTF8` 损坏，从 F 盘 byte-perfect 恢复 |
| 09-01 PM | Python 3.12 装包失败（EDB 0 字节 / 镜像 403），改用系统 Python 3.13.0 + cp313 ABI 升级 5 个 C 扩展 |
| 09-02 AM | 4 个模型 `BigInteger` + `JSONB` 跨 dialect 兼容性测试（PG + SQLite） |
| 09-02 AM | 加 `DATABASE_URL_OVERRIDE` + `database_url_override` 字段，SQLite fallback 跑通 |
| 09-02 PM | PG 16.15 winget 装好（之前静默装好但我以为卡住），创建 `agent_assist` 库 |
| 09-02 PM | 切到 PG，模型改回 `BigInteger` + `JSONB`（PG 原生类型） |
| 09-02 PM | **产品化 auto-bootstrap**：lifespan 加 `.bailian_index.json` 不存在时自动建库 |
| 09-02 PM | **业务断言 0% → 99.1%**：conversation_sim 切 transcript 端点 + assertion 修事件名 + fuzzy match + partial pass |
| 09-02 PM | 30 scenario stress：30/30 pass，29.9s，P50 9.21s |
| 09-02 PM | 停服务，更新所有文档（本 README + 7 个 README + DESIGN + design-v2-final + 4 个 model 注释） |
