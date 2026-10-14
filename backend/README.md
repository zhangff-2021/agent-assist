# 坐席辅助系统 - Backend

> 智能坐席辅助系统 MVP 后端 · FastAPI / **Python 3.13** / **PostgreSQL 16.15**
> 当前位置：`D:\minimax-workspace\projects\transfer-20260901\agent-assist\backend\`
> 原位置：`G:\workspace\agent-assist`（2026-09 迁移）

## 项目结构

```
backend/
├── app/
│   ├── core/                  配置（pydantic-settings，含 DATABASE_URL_OVERRIDE 切换）
│   │   └── config.py
│   ├── db/                    数据库
│   │   └── database.py
│   ├── models/                ORM 模型（4 张表，PG BigInteger + JSONB）
│   │   ├── assistant_session.py
│   │   ├── assistant_interaction_log.py
│   │   ├── assistant_summary.py
│   │   └── task_record.py
│   ├── schemas/               Pydantic schemas（预留）
│   ├── api/v1/                REST API
│   │   ├── sessions.py        会话管理
│   │   └── knowledge.py       知识库管理（手动同步 + bailian 建库）
│   ├── ws/                    WebSocket
│   │   └── routes.py          事件推送 + /ws/transcript 文本直推
│   ├── services/
│   │   ├── funasr/            FunASR 双通道客户端
│   │   ├── assistant/         IntentMatcher / BailianClient / RecommendationService / RagWorker
│   │   ├── knowledge/         KnowledgeBaseManager + KnowledgeBaseBootstrap
│   │   ├── queue/             TaskQueue（InMemory + RabbitMQ 双实现）
│   │   ├── rag/              百炼 RAG（Week 2）
│   │   └── cache/            Redis 缓存（Week 2）
│   └── main.py                FastAPI 入口（含 lifespan auto-bootstrap）
├── scripts/
│   └── init_db.sql            4 张表 DDL（PG bigint + jsonb）
├── tests/
│   ├── unit/                  单元测试
│   ├── integration/           集成测试（需 PG）
│   ├── conftest.py
│   └── pytest.ini
├── requirements.txt
└── .env                       运行时配置（含 DASHSCOPE_API_KEY）
```

## 快速开始

### 1. 启动 PostgreSQL

```powershell
# 管理员 PowerShell
Start-Service postgresql-x64-16
Test-NetConnection 127.0.0.1 -Port 5432
```

### 2. 初始化数据库

```powershell
# 数据库应在 transfer 过程已建好（agent_assist 库 + 4 张表）
# 如果是全新 PG 实例，手动建库：
& 'C:\Program Files\PostgreSQL\16\bin\psql.exe' -U postgres -c "CREATE DATABASE agent_assist;"
cd D:\minimax-workspace\projects\transfer-20260901\agent-assist\backend
& 'C:\Program Files\PostgreSQL\16\bin\psql.exe' -U postgres -d agent_assist -f scripts\init_db.sql
```

### 3. 配置 .env

`.env` 在 transfer 时已经带过来，路径：

```
D:\minimax-workspace\projects\transfer-20260901\agent-assist\backend\.env
```

**关键字段**：

```env
# 阿里云百炼
DASHSCOPE_API_KEY=sk-xxxxx
BAILIAN_WORKSPACE_ID=llm-5llsz8d9i2gsx8i1
BAILIAN_KNOWLEDGE_ID=6huf5odjx4   # 启动时由 .bailian_index.json 覆盖

# PostgreSQL
POSTGRES_HOST=127.0.0.1
POSTGRES_PORT=5432
POSTGRES_USER=postgres
POSTGRES_PASSWORD=postgres
POSTGRES_DB=agent_assist

# 百炼自动建库（产品化）
BAILIAN_AUTO_BOOTSTRAP=true
```

**`DATABASE_URL_OVERRIDE` 是备用字段**：默认留空（用 `db_*` 字段拼 postgresql+asyncpg URL）。需要临时切到 SQLite 跑测试时填：

```env
DATABASE_URL_OVERRIDE=sqlite+aiosqlite:///D:/.../test.db
```

不推荐生产环境用 SQLite，仅用于本地开发 / 单元测试 / 离线 Demo。

### 4. 启动 Backend

```powershell
cd D:\minimax-workspace\projects\transfer-20260901\agent-assist\backend
$env:PYTHONPATH = "D:\minimax-workspace\projects\transfer-20260901\agent-assist\.site-packages;D:\minimax-workspace\projects\transfer-20260901\agent-assist\backend"
py -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

启动后日志应包含：

```
✓ 数据库初始化完成
✓ TaskQueue 初始化: InMemoryTaskQueue
✓ 百炼 index 状态已加载: knowledge_id=... mode=real
✓ BailianClient mode=REAL workspace=llm-5llsz8d9i2gsx8i1
✓ RecommendationService 就绪
✓ RAG worker handler 已注册 → rag.queue
```

### 5. 验证

- `http://127.0.0.1:8000/` → 服务信息
- `http://127.0.0.1:8000/docs` → Swagger UI
- `http://127.0.0.1:8000/health` → 健康检查

## 核心设计要点

### 4.1 lifespan auto-bootstrap（产品化）

`app/main.py` 的 `lifespan` 启动时：

1. **读 `.bailian_index.json`**（如果存在）→ 用里面的 `knowledge_id` 覆盖 `settings.bailian_knowledge_id`
2. **如果 `.bailian_index.json` 不存在 + `BAILIAN_AUTO_BOOTSTRAP=true`**（默认）→ 自动调 `KnowledgeBaseBootstrap.run()` 把 `knowledge/` 下所有文档建为新 index，写回 `.bailian_index.json`
3. **如果 auto-bootstrap 失败** → 降级 mock 模式运行，业务可通过 `POST /api/v1/knowledge/bailian/sync` 重试

设计动机：产品交付时客户拿到部署包就能跑，**不需要手动登录百炼控制台建库**。

### 4.2 `/ws/transcript` 文本直推端点

`app/ws/routes.py` 提供 `/ws/transcript/{role}` 端点，绕过 ASR 直接发 text（is_final=true 触发 RAG）。

**为什么需要这个端点**：
- 真实链路：PCM 音频流 → FunASR → text → RAG（链路长、协议细节待定）
- 端到端测试时：用真实剧本 text 直接喂，能精准控制 RAG 触发条件，加速回归测试
- Week 2 接入真实 FunASR 后，端到端测试切回 PCM 推流路径

**协议**：

```json
{
  "session_id": "sess_xxx",
  "text": "我刚才在 XX 路口被追尾了",
  "is_final": true,
  "seq": 1
}
```

### 4.3 模型类型：BigInteger + JSONB

4 张表主键一律用 `BigInteger`（不是 `Integer`），AI 数据字段（`ai_recommended_knowledge` / `todo_items` / `payload` / `result`）一律用 PG 原生 `JSONB`（不是 `JSON`）。

**为什么不用 `Integer`**：长期业务量 + 高并发下，`Integer`（int32）2.1B 上限虽然不会立刻达到，但生产规范统一用 `BigInteger` 避免后续迁移。

**为什么不用跨 dialect 的 `JSON`**：JSONB 在 PG 上有 GIN 索引、原生查询函数、约束；跨 dialect 的 `JSON` 落到 PG 会变成 `text`，丢失所有 JSONB 优势。代码里所有模型都用 `from sqlalchemy.dialects.postgresql import JSONB`，这是产品化的正确选择。

### 4.4 事件名清单

后端推 WS 事件统一用以下名字（前端必须对齐）：

| 事件 | 触发时机 |
|---|---|
| `SESSION_CREATED` | 会话创建 |
| `ASR_TEXT_UPDATE` | ASR 流式输出 |
| **`ASSISTANT_RECOMMENDATION`** | RAG 推荐就绪 |
| `SUMMARY_READY` | 摘要就绪 |
| `SESSION_ENDED` | 通话挂断 |
| `TASK_STATUS` | 异步任务状态变化 |

> **注意**：`ASSISTANT_RECOMMENDATION` 是当前真实事件名（v2.1 修正版），早期设计文档里写的 `AI_ASSIST_UPDATE` 已废弃。如有历史代码 / 旧测试报告引用旧名，请用此表对齐。

## 运行测试

```powershell
cd D:\minimax-workspace\projects\transfer-20260901\agent-assist\backend
$env:PYTHONPATH = "...\.site-packages;...\backend"

# 单元测试（不需要 PG）
py -m pytest tests/unit -v
# → 56 passed

# 集成测试（需要 PG 跑起来）
$env:INTEGRATION_TEST=1
py -m pytest tests/integration -v
# → 5 passed（含中文 roundtrip）
```

## 已实现功能（v2.1 状态）

### 4 张数据表
- `assistant_session` - 坐席辅助会话表（BigInteger PK）
- `assistant_interaction_log` - 交互记录表（BigInteger + JSONB）
- `assistant_summary` - 通话摘要表（BigInteger + JSONB）
- `task_record` - 异步任务追踪表（BigInteger + JSONB）

### REST API
- `POST /api/v1/assistant/sessions` - 创建会话
- `GET /api/v1/assistant/sessions` - 会话列表
- `GET /api/v1/assistant/sessions/{id}` - 查询会话
- `PATCH /api/v1/assistant/sessions/{id}` - 更新会话状态（挂断时 status=CLOSED）
- `GET /api/v1/assistant/sessions/{id}/summary` - 获取摘要
- `PATCH /api/v1/assistant/sessions/{id}/summary` - 保存摘要
- `POST /api/v1/assistant/search` - 坐席主动搜索
- `POST /api/v1/knowledge/bailian/sync` - 手动触发百炼知识库同步

### WebSocket
生产音频接入使用鉴权端点：`WSS /ws/agent-assist/call/{role}`，其中 `role` 为 `agent` 或 `customer`。
连接建立后第一条消息必须是 `type=auth` 的 JSON，包含 `token` 和
`tenant_id`、`call_id`、`seatNumber`、`session_id`、`channelNumber`；通过后服务端返回
`{"type":"auth_ok","tenant":{"tenant_id":"..."}}`，失败返回 `type=error` 后关闭连接。
同一通电话使用相同的 `(tenant_id, call_id)`，两条连接使用各自独立的 `session_id`。
assistant 连接建立后首帧必须发送 JSON：`type=auth`、`token`、`tenant_id`、
`seat_number`、`password`。服务端通过 `AGENT_ASSIST_API_KEY` 严格校验 token；
配置可选的 `AGENT_ASSIST_PASSWORD` 后也会校验 password，否则 password 仅要求非空。
- `WS /ws/assistant` - AI 事件推送（前端订阅，连接后首帧认证）
- `WS /ws/transcript/agent` - 文本直推（agent 通道，绕过 ASR）
- `WS /ws/transcript/customer` - 文本直推（customer 通道，绕过 ASR）

assistant 订阅按 `(tenant_id, seat_number)` 绑定，连接地址为 `WSS /ws/assistant`，
凭据通过连接后的首条认证 JSON 发送，不放在 URL 查询参数中。音频连接的
`session_id` 会映射到所属坐席，因此同一坐席可用一条长连接接收多通电话的事件。

### 服务层
- `FunASRDualChannel` - 双通道 FunASR 客户端
- `TaskQueue` 抽象 + `InMemoryTaskQueue` + `RabbitMQTaskQueue` 双实现
- `IntentMatcher` - 30 意图模板匹配
- `BailianClient` - 阿里云百炼 SDK 封装（mock/real 双模式）
- `RecommendationService` - 意图→知识→话术 推荐服务
- `RagWorker` - rag.queue 异步消费者
- `KnowledgeBaseManager` + `KnowledgeBaseBootstrap` - 百炼知识库管理 + auto-bootstrap
- 自动降级：MQ 不可用时回退到 InMemory

## 下一步（Week 2）

- FunASR 真链路接入（PCM 推流协议落地）
- 百炼 retrieve 真链路
- 知识库文档冷启动 UI
- 端到端模型（qwen3-audio-realtime-plus）评估

## 配套文档

- [项目根 README](../README.md)
- [v2.1 设计文档](../design-v2-final.md)
- [意图模板库](../intent-templates.json)
- [知识库清单](../knowledge-base-checklist.md)
- [模拟测试环境](../test-env/)
- [路径迁移文档](../docs/MIGRATION.md)
- [变更日志](../docs/CHANGELOG.md)
