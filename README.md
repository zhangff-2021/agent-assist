# 坐席辅助系统（agent-assist）

> 保险坐席 AI 实时辅助 · FastAPI + PostgreSQL 16 + 阿里云百炼 RAG
> **当前部署位置**：`D:\minimax-workspace\projects\transfer-20260901\agent-assist\`
> **原部署位置**：`G:\workspace\agent-assist`（2026-09 迁移到 D 盘）

智能坐席辅助系统为保险客服坐席提供 AI 驱动的实时辅助能力——**双声道语音转写 → 智能知识推荐 → 意图识别 → 话术推荐 → 通话摘要**。坐席听电话的过程中，AI 同步把"该怎么答 / 该引用哪条条款 / 该按哪个 SOP 走"推到屏幕上。

---

## 1. 系统组成

| 子项目 | 作用 | 入口 |
|---|---|---|
| **agent-assist**（本项目） | 主后端 + 知识库 + 端到端测试 | 你正在看 |
| realtime-voice-customer-service | 语音电话机器人产品线 | 兄弟项目 |
| voice-customer-service-arch | 语音客服架构 | 兄弟项目 |
| QiuLang | 丘朗项目 | 兄弟项目 |
| pocket | Pocket 项目 | 兄弟项目 |
| midscene | Midscene AI 自动化测试 | 兄弟项目 |

> 7 个项目随同 transfer 一起搬到 `D:\minimax-workspace\projects\transfer-20260901\`，共 268.40 MB / 10960 文件。

---

## 2. 目录结构

```
agent-assist/
├── README.md                         本文件
├── backend/                          FastAPI 后端
│   ├── README.md                     后端文档
│   ├── app/                          应用代码
│   │   ├── main.py                   入口（lifespan auto-bootstrap）
│   │   ├── core/config.py            pydantic-settings 配置
│   │   ├── models/                   4 张表 ORM（PG bigint+jsonb）
│   │   ├── db/database.py            asyncpg 异步引擎
│   │   ├── services/assistant/       意图匹配 + 百炼 RAG 客户端 + 推荐服务
│   │   ├── services/knowledge/       百炼知识库管理 + auto-bootstrap
│   │   ├── services/queue/           TaskQueue（InMemory + RabbitMQ）
│   │   ├── api/v1/                   REST API
│   │   └── ws/                       WebSocket 路由（含 /ws/transcript）
│   ├── scripts/                      工具脚本（init_db.sql / KB 构建）
│   ├── tests/                        单元测试 + 集成测试
│   └── .env                          运行时配置（含 DASHSCOPE_API_KEY）
├── knowledge/                        39 篇保险业务知识文档（KB）
│   ├── KB-001_犹豫期退保操作指引.md
│   ├── ...
│   └── .bailian_index.json           百炼 index 状态（auto-bootstrap 产物）
├── intent-templates.json             30 个意图模板
├── design-v2-final.md                v2.1 技术设计文档
├── design-v2-changelog.md            v1→v2 变更对照
├── docs/                             项目文档
│   ├── MIGRATION.md                  路径迁移指南（G→D 盘）
│   └── CHANGELOG.md                  本次迁移变更日志
└── test-env/                         端到端测试环境
    ├── README.md                     测试环境文档
    ├── DESIGN.md                     测试环境设计文档
    ├── scenarios/                    30 个剧本
    ├── audio_cache/                  预生成 TTS 音频
    ├── scripts/                      conversation_sim / concurrent_sim / assertion_runner
    ├── logs/                         事件日志
    └── reports/                      测试报告
```

---

## 3. 当前技术栈（2026-09 状态）

| 组件 | 选型 | 说明 |
|---|---|---|
| Python | **3.13.0** | 系统已装，cp313 ABI；C 扩展（pydantic/asyncpg/aiohttp/dashscope/greenlet）按 cp313 升级 |
| 数据库 | **PostgreSQL 16.15** | 本机 `C:\Program Files\PostgreSQL\16\`，服务名 `postgresql-x64-16` |
| ORM | SQLAlchemy 2.x async | 4 张表主键用 **BigInteger**，AI 数据字段用 **JSONB**（PG 原生） |
| 框架 | FastAPI 0.115+ | 异步、WebSocket 友好 |
| 队列 | InMemory（默认）/ RabbitMQ | 不可用时自动降级 |
| LLM / RAG | 阿里云百炼 qwen-plus + Knowledge Studio | mock/real 双模式 |
| ASR | 阿里云 FunASR（qwen-audio-3.0-asr-flash） | 双通道 |
| 测试 | pytest + 自研模拟器 | 单元 + 集成 + 端到端 |

---

## 4. 快速启动

### 4.1 启动 PostgreSQL

```powershell
# 管理员 PowerShell
Start-Service postgresql-x64-16
# 验证
Test-NetConnection 127.0.0.1 -Port 5432
```

### 4.2 启动 Backend

```powershell
cd D:\minimax-workspace\projects\transfer-20260901\agent-assist\backend
$env:PYTHONPATH = "D:\minimax-workspace\projects\transfer-20260901\agent-assist\.site-packages;D:\minimax-workspace\projects\transfer-20260901\agent-assist\backend"
py -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

启动日志里应看到：
```
✓ 数据库初始化完成
✓ TaskQueue 初始化: InMemoryTaskQueue
✓ 百炼 index 状态已加载: knowledge_id=6huf5odjx4 mode=real
✓ BailianClient mode=REAL workspace=llm-5llsz8d9i2gsx8i1
✓ RecommendationService 就绪
✓ RAG worker handler 已注册 → rag.queue
```

> **如果 `.bailian_index.json` 不存在**（首次部署 / 全新环境），lifespan 会自动调 `KnowledgeBaseBootstrap.run()` 把 `knowledge/` 下所有文档建为新 index，写回 `knowledge_id`——**无需手动登录百炼控制台建库**。这是产品化要求：客户拿到部署包就能跑，不需要在百炼后台做任何操作。

### 4.3 验证

```powershell
# 健康检查
curl http://127.0.0.1:8000/health
# → {"status":"ok","env":"development","version":"0.1.0"}

# Swagger UI
Start-Process http://127.0.0.1:8000/docs
```

### 4.4 跑测试

```powershell
# 单元测试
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
py scripts/concurrent_sim.py --concurrency 10 --mode stress
# → 30/30 success, 29.9s, P50 9.21s
```

---

## 5. 配套文档

| 文档 | 说明 |
|---|---|
| [backend/README.md](backend/README.md) | 后端开发文档（接口、模型、扩展点） |
| [test-env/README.md](test-env/README.md) | 端到端测试环境使用说明 |
| [test-env/DESIGN.md](test-env/DESIGN.md) | 测试环境设计文档 |
| [design-v2-final.md](design-v2-final.md) | v2.1 技术设计文档（架构、接口、模型） |
| [design-v2-changelog.md](design-v2-changelog.md) | v1→v2 设计变更对照 |
| [docs/MIGRATION.md](docs/MIGRATION.md) | G 盘 → D 盘 路径迁移指南 |
| [docs/CHANGELOG.md](docs/CHANGELOG.md) | 2026-09 迁移变更日志 |
| [intent-templates.json](intent-templates.json) | 30 个意图模板 |
| [knowledge-base-checklist.md](knowledge-base-checklist.md) | 39 篇知识库清单 |

---

## 6. 已知限制 / 后续路线

- **FunASR 真链路尚未打通**：当前模拟器走 `/ws/transcript` 端点发真实 text（绕开 ASR 协议），FunASR 协议落地是 Week 2 P0
- **百炼 retrieve 真链路**：受 dashscope "知识检索服务" 开通状态影响，mock 模式可全跑通
- **第二阶段**：SOP 状态机、实时质检、用户画像、工单联动（详见 design-v2-final.md §1.3）
- **第三阶段**：端到端模型（qwen3-audio-realtime-plus）替代 ASR+LLM 分步方案

---

## 7. 联系人

- 项目 owner: zhouli
- Mavis 知识库：见 `~/.minimax/memory/`
