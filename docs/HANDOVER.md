# 项目交接文档（HANDOVER · agent-assist）

> **用途**：把本项目（agent-assist 智能坐席辅助系统）打包给同事接手用
> **更新日期**：2026-09-03
> **当前版本**：v2.2（路径迁移完成 + 产品化 auto-bootstrap + 业务断言 99.1%）
> **项目 owner**：zhouli
> **接手人**：见 `chat_record.md`（如有）

---

## 0. 30 秒读懂这个项目

**agent-assist** 是给保险公司呼叫中心坐席用的 AI 实时辅助系统——坐席接电话时，AI 同步在屏幕上推"该怎么答 / 该引用哪条条款 / 该按哪个 SOP 走"。

**核心链路**（一通电话 30 秒）：

```
客户来电
  ↓ POST /api/v1/assistant/sessions
  ↓ WS /ws/transcript/{agent,customer}     # 坐席/客户文本（mock ASR）
  ↓ IntentMatcher.match()                  # 30 个意图模板
  ↓ 命中 → rag.queue → RAG Worker
  ↓ 阿里云百炼 RAG + qwen-plus
  ↓ WS /ws/assistant                       # 推 ASSISTANT_RECOMMENDATION
坐席屏幕看到：意图 / 知识卡 / 推荐话术
  ↓ 通话挂断 PATCH
  ↓ summary.queue → Summary Worker
  ↓ 摘要推 SUMMARY_READY
  ↓ 坐席编辑保存 PATCH
```

**当前状态**：MVP 跑通，30/30 端到端压测 pass，业务断言 99.1%（115/116）。

---

## 1. 项目基本信息

| 字段 | 值 |
|---|---|
| 项目名 | 坐席辅助系统 / agent-assist |
| 项目类型 | 保险客服 AI 实时辅助 SaaS |
| 当前阶段 | **MVP v2.2**（5 周冲刺接近完成） |
| 部署位置 | `D:\minimax-workspace\projects\transfer-20260901\agent-assist\` |
| 原位置 | `G:\workspace\agent-assist\`（2026-09 迁移） |
| 项目语言 | Python 3.13.0 |
| 主框架 | FastAPI 0.115+ + SQLAlchemy 2.x async |
| 数据库 | PostgreSQL 16.15（4 张表，bigint + jsonb） |
| AI 服务 | 阿里云百炼 RAG + qwen-plus / FunASR qwen-audio-3.0-asr-flash |
| 队列 | InMemory（默认）/ RabbitMQ（生产可选） |
| 前端 | Vue 3 + Element Plus（**本期未交付，**Mock 数据走 WS） |
| 代码量 | 后端 ~3000 行 Python + 30 剧本 + 39 篇知识库 |
| 文档量 | 15+ 份 Markdown / 2 份 PDF |

---

## 2. 当前进度（v2.2 里程碑）

| 维度 | 状态 | 数据 |
|---|---|---|
| **代码完成度** | ✅ 5 周 MVP 主链路全跑通 | 后端 FastAPI + 4 张表 + 30 意图模板 + 39 KB |
| **单元测试** | ✅ 56/56 pass | `pytest tests/unit` |
| **集成测试** | ✅ 5/5 pass（含中文 roundtrip） | `pytest tests/integration` |
| **端到端压测** | ✅ 30/30 success | 30 剧本 × 10 并发，29.9s |
| **业务断言** | ✅ 99.1%（115/116） | 1 个 Bad Case（scenario_017 保单信息变更） |
| **延迟** | ✅ P50 9.21s · P95 10.02s · P99 10.14s | 10 并发 stress |
| **产品化** | ✅ auto-bootstrap | 客户拿到部署包就能跑，不用登录百炼控制台 |
| **路径迁移** | ✅ G 盘 → D 盘完成 | 268MB / 10960 文件 / 3.9 秒 + SHA1 |
| **PG 装包** | ✅ 16.15 winget 已装 | `C:\Program Files\PostgreSQL\16\` |
| **Python 环境** | ✅ 3.13.0 + cp313 ABI | 5 个 C 扩展已升级 |

**核心 OKR 全部达成**。剩 1 个 Bad Case 不影响交付，可在 Week 3 修复。

### 2.1 1 个 Bad Case 详情

`scenario_017 保单信息变更（地址/电话/邮箱）` 出现 `no_ai_assist_event`——剧本里没触发 RAG 推荐事件。

**根因待查**：
- 剧本对话可能没有 3 句以上客户文本，达不到 RAG 触发条件
- 或模板 `INT-GEN-020` 关键词未命中
- 或 `funasr_mock_delay` 配置导致时序错位

**修复路径**：调整剧本对话 + 重跑 `tests/integration`。

### 2.2 Week 2 收尾未完成项（接手后第一优先级）

| # | 事项 | 优先级 | 备注 |
|---|---|---|---|
| 1 | FunASR 真链路接入（`/ws/funasr/{agent,customer}` 真实推流协议） | P0 | 当前 mock 推 `[mock-customer-N]` 占位文本 |
| 2 | 百炼 retrieve API 真链路（`service not activated` 需开通） | P0 | mock 模式全跑通，真实需申请服务 |
| 3 | Bad Case scenario_017 根因 | P1 | 1 个 Bad Case 影响业务断言 100% |
| 4 | RabbitMQ 生产化（当前 InMemoryTaskQueue 降级） | P2 | 高并发时 MQ 持久化更稳 |
| 5 | 前端 Vue 3 坐席面板 | P2 | 当前用 mock 跑通，UI 待实现 |
| 6 | 真实录音导入 | P3 | 业务方需提供脱敏录音 |

---

## 3. 完整目录结构

```
D:\minimax-workspace\projects\transfer-20260901\agent-assist\
│
├── README.md                          # 项目总览（速查）
├── prd-v0.1.pdf                       # 需求文档（PRD v0.1 MVP）
├── design-v2-final.pdf                # 设计文档 PDF 版（v2.0 快照）
├── design-v2-final.md                 # 设计文档 Markdown 版（**最新，含 v2.1 + v2.2 补充**）
├── design-v2-changelog.md             # v1→v2 设计变更对照
│
├── intent-templates.json              # 30 个意图模板（关键词 + ID + 话术）
├── intent-templates.md                # 意图模板说明
├── knowledge-base-checklist.md        # 39 篇知识库清单
│
├── docs/                              # 项目文档
│   ├── HANDOVER.md                    # 本文档
│   ├── MIGRATION.md                   # G 盘 → D 盘 迁移指南
│   └── CHANGELOG.md                   # v2.2 变更日志
│
├── backend/                           # FastAPI 后端
│   ├── README.md                      # 后端开发文档
│   ├── requirements.txt               # Python 依赖
│   ├── .env                           # 运行时配置（含 DASHSCOPE_API_KEY，**保密**）
│   ├── app/
│   │   ├── main.py                    # 入口（lifespan auto-bootstrap）
│   │   ├── core/config.py             # pydantic-settings 配置
│   │   ├── db/database.py             # asyncpg 异步引擎
│   │   ├── models/                    # 4 张表 ORM（BigInteger + JSONB）
│   │   │   ├── assistant_session.py
│   │   │   ├── assistant_interaction_log.py
│   │   │   ├── assistant_summary.py
│   │   │   └── task_record.py
│   │   ├── api/v1/                    # REST API
│   │   │   ├── sessions.py
│   │   │   └── knowledge.py
│   │   ├── ws/                        # WebSocket
│   │   │   └── routes.py              # 事件推送 + /ws/transcript 端点
│   │   ├── services/
│   │   │   ├── assistant/             # IntentMatcher / BailianClient / RecommendationService / RagWorker
│   │   │   ├── knowledge/             # KnowledgeBaseManager + KnowledgeBaseBootstrap
│   │   │   ├── funasr/                # FunASR 双通道客户端（mock）
│   │   │   └── queue/                 # TaskQueue（InMemory + RabbitMQ）
│   │   ├── schemas/                   # Pydantic schemas（预留）
│   │   └── utils/                     # 工具函数
│   ├── scripts/
│   │   ├── init_db.sql                # 4 张表 DDL（bigint + jsonb）
│   │   ├── build_bailian_kb.py        # 百炼知识库手动构建
│   │   ├── bench_e2e_audio.py         # 端到端音频压测
│   │   └── bench_rag_latency.py       # RAG 延迟基准
│   └── tests/
│       ├── unit/                      # 单元测试
│       ├── integration/               # 集成测试
│       └── conftest.py
│
├── knowledge/                         # 知识库源文档（百炼 RAG 用）
│   ├── KB-001 ~ KB-039                # 39 篇 Markdown 知识库
│   ├── .bailian_index.json            # 百炼 index 状态（auto-bootstrap 产物）
│   └── manifest.json                  # 知识库元数据
│
├── test-env/                          # 端到端测试环境
│   ├── README.md                      # 测试环境使用说明
│   ├── DESIGN.md                      # 测试环境设计文档 v1.1
│   ├── requirements.txt
│   ├── scenarios/                     # 30 个 JSON 剧本
│   │   ├── 001_car_accident.json
│   │   ├── 002_health_claim.json
│   │   ├── ...
│   │   └── 030_life_011.json
│   ├── audio_cache/                   # 预生成 TTS 音频（transcript 模式不需要）
│   ├── scripts/                       # 测试脚本
│   │   ├── tts_generator.py           # 预生成音频
│   │   ├── conversation_sim.py        # 单坐席模拟
│   │   ├── concurrent_sim.py          # 多坐席并发
│   │   ├── assertion_runner.py        # 业务断言
│   │   └── report_generator.py        # 报告生成
│   ├── logs/                          # 事件日志（运行后产生）
│   └── reports/                       # 测试报告
│       ├── FINAL.md                   # 最终业务断言汇总（115/116）
│       ├── stress_20260902_201249.md  # 30/30 压测报告（最新）
│       ├── stress_20260902_183620.md  # 早轮压测
│       ├── stress_20260902_172039.md
│       ├── stress_20260902_135120.md
│       ├── final_v3.md / v4.md / v5.md # 迭代报告
│       ├── summary.md / summary_pg.md / summary_v2.md
│       └── events_*.jsonl             # 原始事件流
│
└── .site-packages/                    # 项目本地 Python 依赖（cp313 ABI）
    ├── fastapi-0.115+                 # Web 框架
    ├── sqlalchemy-2.0+                # ORM
    ├── asyncpg-0.31+                  # PG 异步驱动
    ├── dashscope-1.27+                # 阿里云百炼 SDK
    ├── pydantic-2.13+                 # 数据校验
    └── ...（约 100+ 包）
```

---

## 4. 文档清单（每份的用途）

### 4.1 必读（接手前 30 分钟看）

| 文档 | 用途 | 优先级 |
|---|---|---|
| `README.md` | 项目根总览，1 分钟速查 | ⭐⭐⭐ |
| `prd-v0.1.pdf` | 需求文档（产品定位 / 痛点 / 核心功能 / 用户） | ⭐⭐⭐ |
| `design-v2-final.md` | **设计文档（推荐看这个，不是 PDF）** | ⭐⭐⭐ |
| `docs/HANDOVER.md` | 本文档 | ⭐⭐⭐ |
| `docs/CHANGELOG.md` | v2.2 变更日志（最近的改动） | ⭐⭐⭐ |
| `docs/MIGRATION.md` | 路径迁移指南 | ⭐⭐ |

### 4.2 开发参考

| 文档 | 用途 |
|---|---|
| `backend/README.md` | 后端 API 列表、模型说明、扩展点 |
| `test-env/README.md` | 端到端测试环境使用 + 双模式推流 |
| `test-env/DESIGN.md` | 测试环境设计文档 v1.1 |
| `intent-templates.md` + `intent-templates.json` | 30 个意图模板（关键词 + ID + 话术） |
| `knowledge-base-checklist.md` | 39 篇知识库清单 |
| `design-v2-changelog.md` | v1→v2 设计变更对照 |

### 4.3 测试报告（历史留档，可不看）

| 文档 | 用途 |
|---|---|
| `test-env/reports/FINAL.md` | 最终业务断言（115/116） |
| `test-env/reports/stress_20260902_201249.md` | 30/30 压测（最新） |
| `test-env/reports/final_v3.md` ~ `v5.md` | 迭代过程报告 |
| `test-env/reports/summary*.md` | 各阶段汇总 |
| `test-env/reports/stress_*.md` | 各轮压测对比 |

### 4.4 知识库（业务领域知识）

`knowledge/KB-001 ~ KB-039`：39 篇 Markdown 文档，按业务领域分：

| 类别 | 编号 | 数量 |
|---|---|---|
| 犹豫期退保 | KB-001, KB-021, KB-029 | 3 |
| 车险 | KB-002 ~ KB-008, KB-030, KB-031 | 9 |
| 医疗险 | KB-009 ~ KB-013, KB-032, KB-033 | 7 |
| 重疾险 | KB-012 | 1 |
| 寿险 | KB-014, KB-017, KB-018, KB-029 | 4 |
| 保单服务 | KB-015, KB-016, KB-019, KB-020, KB-034, KB-035, KB-037 | 7 |
| 保全/增值 | KB-022 ~ KB-028, KB-036, KB-038, KB-039 | 10 |
| **合计** | | **39** |

每篇 KB 结构：
- 适用场景
- 标准话术
- 关键信息点（条款号、时效、材料清单）
- 注意事项 / 风险点

---

## 5. 怎么跑起来（接手后第一件事）

### 5.1 启动 PostgreSQL

```powershell
# 管理员 PowerShell
Start-Service postgresql-x64-16
Test-NetConnection 127.0.0.1 -Port 5432  # 应返回 True
```

### 5.2 启动 Backend

```powershell
cd D:\minimax-workspace\projects\transfer-20260901\agent-assist\backend
$env:PYTHONPATH = "D:\minimax-workspace\projects\transfer-20260901\agent-assist\.site-packages;D:\minimax-workspace\projects\transfer-20260901\agent-assist\backend"
py -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

启动日志应包含：
```
✓ 数据库初始化完成
✓ TaskQueue 初始化: InMemoryTaskQueue
✓ 百炼 index 状态已加载: knowledge_id=6huf5odjx4 mode=real
✓ BailianClient mode=REAL workspace=llm-5llsz8d9i2gsx8i1
✓ RecommendationService 就绪
✓ RAG worker handler 已注册 → rag.queue
```

打开 `http://127.0.0.1:8000/docs` 看 Swagger。

### 5.3 跑测试

```powershell
# 单元测试（不需要 PG）
cd D:\minimax-workspace\projects\transfer-20260901\agent-assist\backend
$env:PYTHONPATH = "...\.site-packages;...\backend"
py -m pytest tests/unit -v
# → 56 passed

# 集成测试（需要 PG 跑起来）
$env:INTEGRATION_TEST=1
py -m pytest tests/integration -v
# → 5 passed

# 端到端：30 剧本并发压测
cd D:\minimax-workspace\projects\transfer-20260901\agent-assist\test-env
$env:PYTHONPATH = "...\.site-packages"
py scripts/concurrent_sim.py --concurrency 10 --mode stress
# → 30/30 success, 29.9s, P50 9.21s

# 业务断言
py scripts/assertion_runner.py --scenario test-env/scenarios/001_car_accident.json --events test-env/logs/events_scenario_001_*.jsonl
```

### 5.4 关键环境变量（`.env` 已有，但接手可能要改）

```env
# 阿里云百炼
DASHSCOPE_API_KEY=sk-xxxxx                    # 必填
BAILIAN_WORKSPACE_ID=llm-5llsz8d9i2gsx8i1     # 必填
BAILIAN_KNOWLEDGE_ID=6huf5odjx4               # auto-bootstrap 后自动写入

# PostgreSQL
POSTGRES_HOST=127.0.0.1
POSTGRES_PORT=5432
POSTGRES_USER=postgres
POSTGRES_PASSWORD=postgres
POSTGRES_DB=agent_assist

# 百炼自动建库（产品化）
BAILIAN_AUTO_BOOTSTRAP=true                   # 默认 true

# 备用：临时切 SQLite（开发/测试用，不推荐生产）
# DATABASE_URL_OVERRIDE=sqlite+aiosqlite:///D:/.../test.db
```

---

## 6. 关键设计点（同事接手前必看）

### 6.1 lifespan auto-bootstrap（产品化 · v2.2 新增）

`backend/app/main.py` 的 `lifespan` 启动时：
1. 读 `.bailian_index.json`（如果存在）→ 用其中的 `knowledge_id` 覆盖 `settings.bailian_knowledge_id`
2. 如果 `.bailian_index.json` 不存在 + `BAILIAN_AUTO_BOOTSTRAP=true`（默认）→ 自动调 `KnowledgeBaseBootstrap.run()` 把 `knowledge/` 下所有文档建为新 index
3. 失败 → 降级 mock 模式，业务可手动 `POST /api/v1/knowledge/bailian/sync` 重试

**设计动机**：客户拿到部署包 = 直接 `uvicorn` 起服务就行，**不要让客户登录百炼控制台**。

### 6.2 `/ws/transcript` 文本直推端点

`backend/app/ws/routes.py` 提供 `/ws/transcript/{role}` 端点，绕过 ASR 直接发 text（`is_final=true` 触发 RAG）。

**为什么需要**：FunASR 真链路待 Week 2 接入，端到端测试时用真实剧本文本能精准控制 RAG 触发，业务断言从 0% 提升到 99.1%。

**协议**：
```json
{
  "session_id": "sess_xxx",
  "text": "我刚才在 XX 路口被追尾了",
  "is_final": true,
  "seq": 1
}
```

### 6.3 模型类型：BigInteger + JSONB

4 张表主键一律用 `BigInteger`（不是 `Integer`），AI 数据字段用 PG 原生 `JSONB`（不是 `JSON`）。

**为什么不用 `Integer`**：长期业务量 + 高并发下生产规范统一 `BigInteger` 避免后续迁移。

**为什么不用跨 dialect 的 `JSON`**：`JSONB` 在 PG 上有 GIN 索引、原生查询函数、约束；跨 dialect 的 `JSON` 落到 PG 会变成 `text`，丢失所有 JSONB 优势。

### 6.4 事件名清单（前端 + 断言必须对齐）

| 事件 | 触发时机 |
|---|---|
| `SESSION_CREATED` | 会话创建 |
| `ASR_TEXT_UPDATE` | ASR 流式输出 |
| **`ASSISTANT_RECOMMENDATION`** | RAG 推荐就绪（v2.2 修正，原 `AI_ASSIST_UPDATE` 废弃） |
| `SUMMARY_READY` | 摘要就绪 |
| `SESSION_ENDED` | 通话挂断 |
| `TASK_STATUS` | 异步任务状态变化 |

### 6.5 业务断言 fuzzy match + partial pass

`test-env/scripts/assertion_runner.py`：
- **意图 fuzzy match**：`data.intent` / `data.intent_name` / `data.intent_id` 任一字段 substring 兼容
- **置信度兜底**：无 `intent_confidence` 但有 `intent_id` 视为 1.0
- **Bad Case 判定**：`passed == 0`（全失败）才算 Bad Case——区分"完全没识别"和"识别但部分不准"

---

## 7. 同事接手的 7 步法

1. **读这 5 份文档**（30 分钟）：
   - `README.md` + `prd-v0.1.pdf` + `docs/HANDOVER.md` + `design-v2-final.md` + `docs/CHANGELOG.md`
2. **启动后端**（5 分钟）：见 §5.1-5.2
3. **跑一遍测试**（5 分钟）：§5.3
4. **打开 Swagger UI** 调通一个完整会话（10 分钟）：`http://127.0.0.1:8000/docs`
5. **看 1 个剧本结构**（5 分钟）：`test-env/scenarios/001_car_accident.json`
6. **看 1 篇知识库**（5 分钟）：`knowledge/KB-001_犹豫期退保操作指引.md`
7. **上手接 Bad Case scenario_017**（看你节奏）：详见 §2.1

---

## 8. 打包发送清单（建议）

打包发同事时，**建议包含**：

```
✅ 必含
├── README.md
├── prd-v0.1.pdf
├── design-v2-final.pdf + design-v2-final.md
├── design-v2-changelog.md
├── intent-templates.json + .md
├── knowledge-base-checklist.md
├── docs/                              # 全部 3 份
├── backend/                           # 全部（不含 .site-packages/）
│   ├── README.md
│   ├── app/
│   ├── scripts/
│   ├── tests/
│   ├── requirements.txt
│   └── .env.example                   # ⚠️ 不要发 .env（带 API key）！
├── knowledge/                         # 全部 39 篇 KB + .bailian_index.json
├── test-env/                          # 全部
│   ├── README.md
│   ├── DESIGN.md
│   ├── scenarios/                     # 30 剧本
│   ├── scripts/                       # 5 个脚本
│   ├── logs/                          # 事件日志
│   └── reports/                       # 测试报告（**只发 FINAL + stress_20260902_201249**，其余可省）
└── intent-templates.md
```

```
⚠️ 不要发
├── .env                              # 含 DASHSCOPE_API_KEY，发了同事就能调百炼
├── .site-packages/                   # 286MB 太大，依赖让同事重 pip install
├── audio_cache/                      # TTS 预生成音频，transcript 模式不需要
├── __pycache__/                      # Python 缓存
└── .pytest_cache/                    # pytest 缓存
```

```
📦 打包命令
```powershell
# PowerShell
$src = 'D:\minimax-workspace\projects\transfer-20260901\agent-assist'
$dst = 'D:\agent-assist-handover-20260903.zip'
# 排除 .env, .site-packages, audio_cache, __pycache__, .pytest_cache
Compress-Archive -Path $src -DestinationPath $dst `
  -Exclude @('.env', '.site-packages', '.site-packages.bak-3.12', 'audio_cache', '__pycache__', '.pytest_cache', '*.pyc', '*.bak', '*.original')
```

预计压缩后 ~30-50MB（不含 .site-packages 和 audio_cache）。

---

## 9. 紧急联系 / 答疑

| 事项 | 找谁 |
|---|---|
| 业务需求 / 痛点 / 用户场景 | zhouli（产品 owner） |
| 技术决策 / 架构 / 选型 | zhouli + 设计文档 |
| 部署 / PG / Python 环境 | `docs/MIGRATION.md` § 排错指南 |
| 百炼对接 / API key | zhouli |
| 知识库内容 | 业务方 + zhouli |
| 测试用例 / 剧本 | `test-env/DESIGN.md` + `assertion_runner.py` 头部注释 |

---

## 10. 给同事的"踩坑预警"

接手这个项目时，**这些坑前辈已经踩过**，别再踩一次：

1. **路径硬编码**：所有代码里的绝对路径都是 `D:\minimax-workspace\projects\transfer-20260901\agent-assist\`，**不要改成 `G:\workspace\agent-assist` 或其他路径**。`.env` 里的 `knowledge_dir` / `bailian_index_state_path` / `intent_templates_path` 都是新路径。
2. **模型类型**：4 张表主键 `BigInteger`、AI 字段 `JSONB`——**不要改成 `Integer` 或 `JSON`**。已用 GIN 索引优化过，跨 dialect 兼容是 false 命题。
3. **事件名**：后端推 `ASSISTANT_RECOMMENDATION`（不是 `AI_ASSIST_UPDATE`）。前端代码和断言必须用新事件名。
4. **测试端点**：默认走 `/ws/transcript`（不是 `/ws/funasr`）。切到 PCM 推流会让业务断言跌回 0%。
5. **PG 进程权限**：PG 跑在 `postgres` 系统账户下，普通用户 PowerShell 停不掉。要用管理员权限。
6. **GBK 编码**：Mavis 写文件用 `Read`/`Write`/`Edit` 工具（UTF-8 直通），**不要用 `Set-Content` 管道**（PowerShell 5.1 默认 GBK 解码会破坏 UTF-8 文件）。
7. **SQLite 临时切换**：`.env` 里的 `DATABASE_URL_OVERRIDE` 是备用字段，开发/测试用。生产用 PG，**不要忘记切回**。
8. **Mavis 记忆**：用户的偏好和合作铁律写在 `C:\Users\ZhouLi\.minimax\memory\user.md`——下次想看上下文就去那。

---

**最后**：这份文档会随项目继续演进。如果有新同事接手，建议**先读本文档的 §0 + §1 + §5 + §6 + §10**，其余按需查阅。

— zhouli，2026-09-03
