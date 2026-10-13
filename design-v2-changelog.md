# 坐席辅助系统技术设计文档 v2.1（含 v2.0 修订说明）

> 基于 v1.0 修订 · 2026-08-20 对齐会议结论（v2.0）
> 2026-08-27 性能分层优化（v2.1）
> 配套 PRD：`prd-v0.1.pdf`（已确认进入设计阶段）
> 原始 v1.0：`design-v1-original.docx`（保留作对照）

---

## v2.0 → v2.1 修订说明

| 修订项 | 变化 | 触发原因 |
|---|---|---|
| 性能指标 | 拆分为 T0~T3 分层（知识卡 500ms / 模板话术 800ms / LLM 首字 1.5s / LLM 完整 3s） | v2.0 的"端到端 1.5s"含糊，坐席要求 1-2s 体感延迟 |
| 业务链路 §2.2 | 补充"分层渲染 + 模板兜底"设计 | 同上 |
| §4.4.2 RAG 模式 | 新增 3 种模式对比（普通/混合/Agentic Search），明确 MVP 选普通 RAG | 百炼 RAG 4.0 多种能力并存需明确选型 |
| §4.4.2 输出策略 | 新增 4 级流式（快答/标准/详细/分段流式） | 80 tokens 限长对复杂场景不够，改为按场景分级 |
| §6 性能 | 重写为 T0~T3 分层指标表 + 降级策略 | 同上 |
| §7.4 测试 | 性能测试项从 5 个扩到 10 个（PT-01~PT-10） | 与新指标对齐 |
| §10 Open Question | 新增 #8（RAG 模式选型）、#9（生成模型选型）、#10（高频意图模板清单） | Week 1-2 待办落地 |
| §11.1 术语表 | 新增 TTFT / T0~T3 / 分级流式 / 预生成缓存 / 模板兜底 | 与新设计同步 |

**核心变化一句话总结**：把"等 LLM 生成完话术再给坐席"改成"分层到达、坐席不等 T3"，坐席 1-2s 内即可用，长内容由知识卡独立承载。

---

## 0. v1.0 → v2.0 修订说明

| 修订项 | 变化 | 来源 |
|---|---|---|
| MVP 范围 | 新增『通话摘要』P0 模块（v1 误放第二阶段） | PRD §3 / 2026-08-20 决策 |
| ASR 接入 | 双通道并行接入（坐席/客户两条独立流） | PRD §1.2 / 2026-08-20 决策 |
| 消息队列 | RabbitMQ 提升至 MVP 必选 | PRD §7 / 2026-08-20 决策 |
| pgvector | 移除 MVP（第二阶段评估） | 2026-08-20 砍项 |
| 前端打字机效果 | 移除 | 2026-08-20 砍项 |
| 摘要页『重新生成』按钮 | 移除 | 2026-08-20 砍项 |
| 数据模型 | 新增 `assistant_summary` 表；`assistant_session` 加 `call_id` | 摘要 P0 化 |
| WebSocket 协议 | `ASR_TEXT_UPDATE` 强制带 `role` 字段；新增 `SUMMARY_READY`、`TASK_STATUS` 事件 | 双声道 + 摘要 |
| RESTful API | 新增 3 个接口：search / get-summary / patch-summary | 主动搜索 + 摘要 |
| 页面设计 | 补齐 PRD 页面 2（摘要确认页）；补齐知识搜索框组件 | PRD §4 缺失项 |
| 排期调整 | 5 周内 +4.5 天工作量，通过 3 项砍项回收 1.5 天 | 见 §8 |

---

## 1. 项目概述

### 1.1 项目背景
（同 v1.0，未变更）

### 1.2 技术选型总览

| 模块 | 技术选型 | 说明 | v2 变更 |
|---|---|---|---|
| 语音识别(ASR) | 阿里云 FunASR | 双通道并行（坐席流 + 客户流） | **+ 双通道** |
| 大语言模型(LLM) | 阿里云百炼 - 通义千问 | 意图识别、知识推荐、话术生成、摘要 | **+ 摘要生成** |
| RAG 引擎 | 阿里云百炼 - Knowledge Studio | 企业级知识库检索 | 无 |
| 任务队列 | **RabbitMQ** | MVP 必选，支持摘要/RAG/审计三类任务 | **v1 推迟→v2 必选** |
| 后端框架 | FastAPI (Python) | 异步、WS、SSE 友好 | 无 |
| 前端框架 | Vue 3 + Element Plus | 双栏布局（左转写 / 右知识+话术） | 无 |
| 数据库 | PostgreSQL | 业务数据 + JSONB | **- pgvector** |
| 实时通信 | WebSocket | 后端→前端 | 协议字段补 role |

### 1.3 分阶段需求覆盖

| 阶段 | 时间 | 目标 | 覆盖率 | 关键功能 |
|---|---|---|---|---|
| **第一阶段（MVP）** | **5 周** | 跑通核心闭环 | **40%** | 实时双声道转写 / 智能知识推荐（含主动搜索）/ 基础意图识别 / 通话摘要（自动生成 + 编辑保存）/ 坐席面板 |
| 第二阶段 | 4-6 周 | 业务融合 | 70-80% | SOP 流程导航 / 实时质检 / 用户画像 / 摘要增强 + 工单自动 / 配置后台 |
| 第三阶段 | 持续 | 全面演进 | 100% | 端到端模型 / 数据飞轮 / 全链路监控 |

### 1.4 MVP 需求覆盖明细

| 需求项 | 状态 | 实现方式 | 说明 |
|---|---|---|---|
| 实时双声道转写 | ✅ MVP | FunASR 双 channel 并行 | 坐席/客户分别上屏 |
| 智能知识推荐 | ✅ MVP | 百炼 Agentic RAG | 边听边推 + 主动搜索 |
| 基础意图识别 | ✅ MVP | 百炼 LLM 联合输出 | 通话级 + 句级 |
| 通话摘要（自动生成） | ✅ MVP | 百炼 LLM 异步生成 | 挂断后 ≤10s |
| 摘要确认页 | ✅ MVP | Vue 页面 + PATCH 接口 | 坐席编辑保存 |
| 坐席主动搜索 | ✅ MVP | 百炼 RAG + REST 搜索接口 | 兜底自动推荐 |
| 业务融合 SOP | ⏳ 二期 | 状态机 | — |
| 实时质检 | ⏳ 二期 | AC 自动机 | 等业务规则 |
| 用户画像 | ⏳ 二期 | CRM 联动 | — |
| 工单联动 | ⏳ 二期 | 工单系统对接 | — |
| 配置管理后台 | ⏳ 二期 | 自建 | — |

---

## 2. 系统架构

### 2.1 架构全景图

（同 v1.0 四层架构：**语音与感知层 / AI 大脑层 / 业务与辅助服务层 / 坐席交互层**）

**v2 关键补充**：
- 语音与感知层：FunASR 开**两个** client channel（agent_stream / customer_stream），session_id 关联同一次通话
- 业务与辅助服务层：新增 **TaskQueue 服务**（RabbitMQ），任务调度解耦

### 2.2 核心业务链路

**客户来电 → 辅助 → 挂断** 的完整链路：

```
1. 进线（话务平台推流）→ 后端建立 session，调 FunASR 双 channel
2. 客户/坐席分别转写 → 流式上屏（带 role 标记）
3. 每 3 句或关键句触发 RAG → 入 rag.queue → 百炼 API → 知识卡片 + 话术 → WebSocket 推前端
4. （并行）坐席可在面板主动搜索 → POST /search → 立即返回
5. 通话挂断 → 入 summary.queue → 百炼 LLM 生成摘要 → 推 SUMMARY_READY 事件
6. 前端跳摘要确认页 → 坐席编辑 → PATCH /summary → 归档
```

### 2.3 降级与可靠性设计

| 故障点 | 降级策略 | 实现 |
|---|---|---|
| FunASR 单通道断连 | 自动重连，3 次失败后该通道标 DEGRADED | 重连 + 心跳 |
| RabbitMQ 不可用 | 任务回退到 FastAPI BackgroundTasks | `TaskQueue` 接口双实现 |
| 百炼 RAG 超时 | 返回兜底知识卡"暂无推荐，请尝试搜索" | 超时 2s 熔断 |
| 百炼摘要超时 | 5min 后允许坐席点击"占位摘要"提交 | 异步轮询 |
| WebSocket 断连 | 前端指数退避重连 | max 5 次 |

---

## 3. 数据模型设计

### 3.1 数据库选型
**PostgreSQL（仅此一个，pgvector 二期评估）**。原因：JSONB 灵活、业务事务、成熟生态。

### 3.2 核心表结构

#### 3.2.1 坐席辅助会话表（`assistant_session`）

```sql
CREATE TABLE assistant_session (
    id              BIGSERIAL PRIMARY KEY,
    session_id      VARCHAR(64) NOT NULL UNIQUE,        -- 会话 ID（自生成 UUID）
    call_id         VARCHAR(64),                       -- 通话 ID（来自话务平台，v2 新增）
    agent_id        BIGINT NOT NULL,                    -- 坐席 ID
    customer_phone  VARCHAR(20),                       -- 客户号码
    skill_group     VARCHAR(50),                       -- 技能组（v2 新增）
    status          VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',  -- ACTIVE / CLOSED
    start_time      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    end_time        TIMESTAMP
);
CREATE INDEX idx_session_call ON assistant_session(call_id);
COMMENT ON TABLE assistant_session IS '坐席辅助会话表（v2 增 call_id / skill_group）';
```

#### 3.2.2 坐席辅助交互记录表（`assistant_interaction_log`）

```sql
CREATE TABLE assistant_interaction_log (
    id                        BIGSERIAL PRIMARY KEY,
    session_id                VARCHAR(64) NOT NULL,
    role                      VARCHAR(10) NOT NULL,    -- CUSTOMER / AGENT / SYSTEM（v2 明确落库）
    content                   TEXT NOT NULL,            -- ASR 转写结果
    seq                       BIGINT NOT NULL,         -- 句序号（v2 新增，便于按序回放）
    is_final                  BOOLEAN NOT NULL DEFAULT FALSE,  -- 是否最终句（流式中区分）
    ai_intent                 VARCHAR(50),
    ai_recommended_knowledge  JSONB,
    ai_generated_reply        TEXT,
    rag_task_id               VARCHAR(64),              -- 关联 rag.queue 任务 ID（v2 新增）
    created_at                TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (session_id) REFERENCES assistant_session(session_id) ON DELETE CASCADE
);
CREATE INDEX idx_interaction_session_time ON assistant_interaction_log(session_id, seq);
COMMENT ON TABLE assistant_interaction_log IS '坐席辅助交互记录表（v2 增 seq / is_final / rag_task_id）';
```

#### 3.2.3 通话摘要表（`assistant_summary`，v2 新增）

```sql
CREATE TABLE assistant_summary (
    id                BIGSERIAL PRIMARY KEY,
    session_id        VARCHAR(64) NOT NULL UNIQUE,
    topic             TEXT,                          -- 议题
    customer_needs    TEXT,                          -- 客户诉求
    conclusion        TEXT,                          -- 结论
    todo_items        JSONB,                         -- 待办列表 [{item, owner, due}]
    raw_text          TEXT NOT NULL,                 -- LLM 原始输出（坐席编辑前的版本）
    edited_text       TEXT,                          -- 坐席编辑后的版本
    is_final          BOOLEAN NOT NULL DEFAULT FALSE,-- 坐席是否已确认保存
    llm_model         VARCHAR(50),                   -- 使用的模型版本（用于效果对比）
    llm_latency_ms    INTEGER,                       -- 摘要生成耗时
    summary_task_id   VARCHAR(64),                   -- 关联 summary.queue 任务 ID
    created_at        TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    edited_at         TIMESTAMP,
    FOREIGN KEY (session_id) REFERENCES assistant_session(session_id) ON DELETE CASCADE
);
COMMENT ON TABLE assistant_summary IS '通话摘要表（v2 新增）';
```

#### 3.2.4 异步任务追踪表（`task_record`，v2 新增）

```sql
CREATE TABLE task_record (
    id          BIGSERIAL PRIMARY KEY,
    task_id     VARCHAR(64) NOT NULL UNIQUE,    -- 任务 ID（与 MQ 消息 ID 一致）
    queue_name  VARCHAR(50) NOT NULL,           -- rag / summary / audit
    session_id  VARCHAR(64),
    status      VARCHAR(20) NOT NULL,          -- PENDING / RUNNING / SUCCESS / FAILED / DEGRADED
    payload     JSONB,                          -- 任务入参快照
    result      JSONB,                          -- 任务结果
    error       TEXT,
    created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    finished_at TIMESTAMP
);
CREATE INDEX idx_task_status ON task_record(status, created_at);
COMMENT ON TABLE task_record IS '异步任务追踪表（v2 新增），用于排障 + 效果评估';
```

---

## 4. 接口规范

### 4.1 通信协议总览

| 通道 | 协议 | 方向 | 用途 |
|---|---|---|---|
| WebSocket（后端→前端） | WS | server push | ASR 文本、AI 推荐、摘要就绪、任务状态 |
| RESTful API | HTTP/JSON | request/response | 会话管理、搜索、摘要 CRUD |
| 阿里云 FunASR | WS（双 channel） | client connect | 语音流入口 |
| 阿里云百炼 | HTTP POST + SSE | request/stream | RAG 检索、LLM 生成 |
| RabbitMQ | AMQP | 内部 | 异步任务调度 |

### 4.2 WebSocket 实时消息协议（后端 → 前端）

#### 4.2.1 连接与鉴权
- 连接：`wss://{host}/ws/assistant?session_id={...}&token={...}`
- 鉴权：JWT，token 由坐席登录后端颁发
- 心跳：30s 一次 ping/pong，60s 无响应视为断连

#### 4.2.2 事件类型清单（v2 修订）

| 事件类型 | 触发时机 | 关键字段 | 备注 |
|---|---|---|---|
| `SESSION_CREATED` | 通话进线 | `session_id, call_id, agent_id, customer_phone` | 前端初始化面板 |
| **`ASR_TEXT_UPDATE`** | ASR 流式输出 | **`role` (agent/customer)**, `seq, content, is_final, timestamp` | **v2 强制带 role** |
| `AI_ASSIST_UPDATE` | RAG 结果就绪 | `intent, knowledge, suggested_reply, confidence` | 含置信度（v2 新增） |
| **`SUMMARY_READY`** | 摘要生成完成 | `summary_id, topic, customer_needs, conclusion, todo_items, raw_text` | **v2 新增** |
| `TASK_STATUS` | 异步任务状态变化 | `task_id, queue, status, progress` | **v2 新增**（如"摘要生成中 30%"） |
| `QUALITY_ALERT` | （第二阶段） | — | 本期不实现，前端可暂不处理 |
| `SESSION_ENDED` | 通话挂断 | `session_id, end_time, duration_sec` | 触发跳转摘要页 |
| `CONNECT_ERROR` | 连接异常 | `code, message` | 前端触发重连 |

#### 4.2.3 关键事件数据结构示例

**ASR_TEXT_UPDATE（v2 双声道）**：
```json
{
  "event_type": "ASR_TEXT_UPDATE",
  "session_id": "call_20260818_001",
  "timestamp": 1723968000000,
  "data": {
    "role": "customer",
    "seq": 42,
    "content": "我家里宽带突然连不上了",
    "is_final": true
  }
}
```

**AI_ASSIST_UPDATE**：
```json
{
  "event_type": "AI_ASSIST_UPDATE",
  "session_id": "call_20260818_001",
  "timestamp": 1723968050000,
  "data": {
    "intent": "broadband_repair",
    "intent_confidence": 0.92,
    "knowledge": {
      "title": "光猫亮红灯故障排查指南",
      "summary": "请引导客户检查光纤接口是否松动...",
      "source_url": "/kb/article/1024",
      "score": 0.87
    },
    "suggested_reply": "您好，光猫亮红灯通常是因为光纤线路问题...",
    "suggested_reply_confidence": 0.78
  }
}
```

**SUMMARY_READY（v2 新增）**：
```json
{
  "event_type": "SUMMARY_READY",
  "session_id": "call_20260818_001",
  "timestamp": 1723969000000,
  "data": {
    "summary_id": 1024,
    "topic": "宽带故障报修",
    "customer_needs": "客户家中宽带无法连接，光猫亮红灯",
    "conclusion": "已指导客户检查光纤接头，问题待跟进",
    "todo_items": [
      {"item": "30 分钟内回访客户确认故障状态", "owner": "agent", "due": "2026-08-18T11:00:00Z"}
    ],
    "raw_text": "（LLM 原始输出文本，供坐席编辑参考）"
  }
}
```

### 4.3 RESTful API 接口

#### 4.3.1 会话管理接口

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/v1/assistant/sessions` | 创建新会话（通话进线时调用） |
| GET | `/api/v1/assistant/sessions/{session_id}` | 查询会话详情 |
| GET | `/api/v1/assistant/sessions` | 会话列表（分页查询） |
| PATCH | `/api/v1/assistant/sessions/{session_id}` | 更新会话状态（挂断时标记 CLOSED） |

**POST /sessions 请求体**：
```json
{
  "call_id": "call_20260818_001",
  "agent_id": 10086,
  "customer_phone": "13800138000",
  "skill_group": "车险理赔"
}
```

#### 4.3.2 知识搜索接口（v2 新增，P0）

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/v1/assistant/search` | 坐席主动搜索知识库（兜底自动推荐） |

**请求体**：
```json
{
  "session_id": "call_20260818_001",
  "query": "微创手术 医疗险 报销",
  "top_k": 5
}
```

**响应**：
```json
{
  "results": [
    {
      "title": "XX 百万医疗险理赔材料清单",
      "summary": "必须提供的材料：出院小结、病理报告、发票原件...",
      "source_url": "/kb/article/2031",
      "score": 0.91,
      "snippet": "出院后 5 个工作日内..."
    }
  ],
  "took_ms": 320
}
```

#### 4.3.3 摘要接口（v2 新增，P0）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/v1/assistant/sessions/{id}/summary` | 获取摘要（含 LLM 原始版 + 坐席编辑版） |
| PATCH | `/api/v1/assistant/sessions/{id}/summary` | 保存坐席编辑后的摘要 |

**PATCH 请求体**：
```json
{
  "topic": "宽带故障报修",
  "customer_needs": "客户家中宽带无法连接",
  "conclusion": "已初步排查，待回访",
  "todo_items": [
    {"item": "30 分钟内回访", "owner": "agent"}
  ],
  "is_final": true
}
```

### 4.4 外部服务调用规范

#### 4.4.1 阿里云 FunASR（v2 双通道）

| 项 | 说明 |
|---|---|
| 对接服务 | 阿里云智能语音交互 - FunASR |
| 协议 | WebSocket（阿里云标准协议） |
| **通道数** | **2 个**（agent_stream / customer_stream） |
| 模式 | 后端作为 client 主动连接，每条通道单独鉴权 |
| 输入 | 坐席或客户通路的 PCM/16kHz 音频流 |
| 输出 | 实时转写文本流（带口语润色） |
| 关键参数 | `enable_words: true, punctuation: false, 口语润色: 开启` |
| **v2 关键约束** | 两条通道共用同一个 `session_id`，便于回放对齐 |

**FunASR 接入示意**：
```
坐席语音流 ──→ [FunASR Client A] ──┐
                                    ├─→ 转写文本(带 role) ─→ RAG
客户语音流 ──→ [FunASR Client B] ──┘
```

#### 4.4.2 阿里云百炼 RAG 调用
（同 v1.0，HTTP POST + SSE 流式，参数不变）

#### 4.4.3 RabbitMQ 任务队列（v2 新增）

**架构**：

| 队列 | 生产者 | 消费者 | 任务类型 | 优先级 |
|---|---|---|---|---|
| `rag.queue` | ASR 服务 | RAG worker | 触发 RAG 检索 + 话术生成 | 高（实时） |
| `summary.queue` | SESSION_ENDED 处理器 | Summary worker | 摘要生成 | 中（话后） |
| `audit.queue` | （第二阶段） | Audit worker | 实时质检 | 低（预留） |

**任务格式（统一）**：
```json
{
  "task_id": "uuid",
  "queue": "rag.queue",
  "session_id": "call_20260818_001",
  "payload": { ... },
  "created_at": 1723968000000,
  "max_retries": 3
}
```

**TaskQueue 接口抽象（双实现）**：
```python
# abstract
class TaskQueue(Protocol):
    def enqueue(self, task: Task) -> str: ...           # 入队，返回 task_id
    def register_handler(self, queue: str, handler: Callable): ...

# rabbitmq impl
class RabbitMQTaskQueue: ...

# fallback impl（MQ 不可用时）
class InMemoryTaskQueue: ...  # 基于 FastAPI BackgroundTasks
```

**降级切换**：启动时检查 RabbitMQ 健康，失败自动用 InMemory。健康检查每 60s 一次，恢复后自动切回。

---

## 5. 页面与交互

### 5.1 页面 1：坐席通话工作台（主页面）

**布局**：左右两栏 + 顶部通话信息栏

```
┌──────────────────────────────────────────────────────────┐
│ 通话信息：call_id | 客户 138xxxx | 时长 02:34 | 静音 | 挂断 │
├──────────────────────────────┬───────────────────────────┤
│  转写面板（左 60%）            │  推荐区（右 40%）           │
│  ┌────────────────────────┐  │  ┌─────────────────────┐  │
│  │ 坐席：您好，请问有什么 │  │  │ 意图：宽带报修         │  │
│  │     可以帮您？         │  │  │ 置信度：92%           │  │
│  ├────────────────────────┤  │  ├─────────────────────┤  │
│  │ 客户：我家宽带连不上   │  │  │ 知识卡：              │  │
│  │ 客户：光猫亮红灯       │  │  │ 光猫亮红灯排查指南    │  │
│  └────────────────────────┘  │  ├─────────────────────┤  │
│  [搜索框：________________🔍] │  │ 话术：                │  │
│                              │  │ "您好，光猫亮红灯..."  │  │
│                              │  │ [采纳] [不感兴趣]      │  │
│                              │  └─────────────────────┘  │
└──────────────────────────────┴───────────────────────────┘
```

**关键交互**：
- 双声道上屏：客户/坐席分块，**当前说话方高亮**（PRD 要求）
- 知识卡片可展开查看详情 + 引用原文（PRD 要求）
- 不感兴趣按钮：把当前卡片标记为已忽略，不再推荐同类
- 搜索框：兜底自动推荐（PRD 要求），回车触发 POST /search

### 5.2 页面 2：通话摘要确认页（v2 新增，PRD P0）

```
┌──────────────────────────────────────────────────────────┐
│ 通话摘要确认 - 客户 138xxxx - 2026-08-18 10:30           │
├──────────────────────────────┬───────────────────────────┤
│  摘要编辑区（左 60%）          │  转写回看区（右 40%）      │
│  ┌────────────────────────┐  │  [可滚动转写]              │
│  │ 议题：[可编辑]          │  │  支持定位到指定句子         │
│  │ 客户诉求：[可编辑]      │  │  双击跳到对应转写位置       │
│  │ 结论：[可编辑]          │  │                           │
│  │ 待办：[可编辑列表]      │  │                           │
│  │ [+ 添加待办]            │  │                           │
│  └────────────────────────┘  │                           │
│  [保存]  [重新生成](已砍)      │                           │
└──────────────────────────────┴───────────────────────────┘
```

**关键交互**：
- 进入页面：自动展示 LLM 生成摘要，坐席可逐块编辑
- 待办列表支持增删改
- 保存：PATCH /summary，is_final=true
- 转写回看支持点击定位摘要引用的原文（增强坐席对 AI 输出的信任）

### 5.3 页面 3：历史通话记录（P1，本期不实现）
（同 v1.0）

### 5.4 页面 4：运营知识库管理页（P1，本期不实现）
（同 v1.0）

---

## 6. 非功能需求

| 类别 | 要求 | v2 调整 |
|---|---|---|
| 性能 | 转写 P50 ≤ 800ms；推荐 P95 ≤ 1.5s；摘要 ≤ 10s | 无 |
| 安全性 | 通话语音与转写文本敏感数据，TLS 传输；凭据不硬编码（env 注入）；权限按角色隔离 | 无 |
| 可用性 | 单点故障不影响主链路；推荐服务降级不影响转写；MQ 故障自动降级到内存队列 | **+ MQ 降级** |
| 可观测 | 全链路日志（[DEBUG] 规范）、调用链追踪、关键指标监控 | **+ task_record 表** |
| 部署 | Docker 化；生产 K8s 蓝绿 | 无 |

---

## 7. 测试项清单（v2 新增，为 TDD 落地准备）

> 按用户工程实践『先写测试项再写代码』，本节列出 v2 的测试矩阵。

### 7.1 模块测试（单元）

| ID | 测试目标 | 用例 | 期望 |
|---|---|---|---|
| UT-01 | FunASR 双通道并发 | 同时推坐席+客户 PCM 流 | 两条流独立转写，role 标记正确 |
| UT-02 | RAG 触发器 | 推入 3 句客户文本 | rag.queue 收到 1 条消息，task_record 落库 |
| UT-03 | 摘要生成 | 推入完整转写文本 | 摘要 P95 ≤ 10s，含四要素 |
| UT-04 | TaskQueue 抽象 | mock MQ 不可用 | 自动切到 InMemory 实现 |
| UT-05 | 搜索接口 | query="微创手术 报销" | 返回 top-5 知识卡，按 score 倒序 |
| UT-06 | 摘要保存 | PATCH /summary 含 is_final=true | 数据库更新，session.status 关联 |

### 7.2 集成测试

| ID | 测试场景 | 验证 |
|---|---|---|
| IT-01 | 完整通话生命周期 | 进线→转写→RAG→搜索→挂断→摘要→保存 全链路通 |
| IT-02 | MQ 故障降级 | 杀掉 RabbitMQ 容器，10s 内切换到 InMemory |
| IT-03 | FunASR 单通道断连 | 关闭坐席通道，客户通道持续转写不中断 |
| IT-04 | 摘要超时兜底 | mock 百炼摘要 5min 未响应，前端收到占位提示 |

### 7.3 业务测试（沿用 v1.0 三案例 + 摘要验证）

| ID | 案例 | 验证点 |
|---|---|---|
| BT-01 | 车险理赔报案 | 意图=车险理赔 / 推荐 SOP 文档 / 话术匹配 / 摘要含"报案" |
| BT-02 | 健康险理赔咨询 | 意图=医疗险理赔 / 推荐材料清单 / 话术合规 / 摘要含"理赔材料" |
| BT-03 | 退保与保全变更 | 意图=退保 / 推荐挽留话术 / 摘要含"退保" |
| BT-04 | （v2 新增）摘要质量 | 三个案例的 LLM 摘要均能通过坐席编辑后保存（编辑率 < 30%） |

### 7.4 性能测试

| ID | 指标 | 目标 |
|---|---|---|
| PT-01 | 转写上屏延迟 P50 | ≤ 800ms |
| PT-02 | 转写上屏延迟 P95 | ≤ 1.5s |
| PT-03 | RAG 推荐延迟 P95 | ≤ 1.5s |
| PT-04 | 摘要生成耗时 P95 | ≤ 10s |
| PT-05 | 端到端通话主链路 | ≤ 1.5s（含 ASR→RAG→前端） |

---

## 8. 开发时间表（5 周单人全栈，v2 调整后）

> 在 v1.0 基础上：+ 摘要 P0 / + RabbitMQ / + 双声道；- pgvector / - 打字机 / - 重新生成。
> 净增 3 天工作量，由 Week 5 压测项和锦上添花吸收。

| 周次 | 核心任务 | 产出 / 里程碑 | 砍项收益 |
|---|---|---|---|
| **Week 1** 基建 + ASR 双通道 | FastAPI 骨架 / PG 建表（含 v2 四张表）/ FunASR 双 channel 接入 / RabbitMQ 部署 + TaskQueue 抽象 | M1: 系统能"听懂"双声道人说话 | 砍 pgvector 节省 0.5 天 |
| **Week 2** 大脑接入（百炼 RAG） | 百炼知识库 + API 调通 / ASR→RAG 链路 / rag.queue 任务 / SSE 解析 / 入库 | M2: 系统能"查资料"并异步思考 | — |
| **Week 3** 实时通信 + 前端 | WebSocket 服务端 / RAG 推送 / Vue 坐席面板（左转写/右知识卡）/ 主动搜索框 / 联调 | M3: AI 结果实时显示，含双声道 | 砍打字机效果 节省 0.5 天 |
| **Week 4** 摘要 + 业务闭环 | summary.queue + Summary worker / 摘要确认页 / 通话生命周期联调 / 进线→辅助→挂断→摘要 | M4: 完整可交互 MVP 跑通 | 砍"重新生成" 节省 0.5 天 |
| **Week 5** 压测 + Bad Case | 真实录音回放 / 端到端延迟验证 / 性能调优 / 摘要质量评估 / Bug 修复 | M5: 可内测，端到端 ≤ 1.5s | 砍项让出 1.5 天，Week 5 缓冲增加 |

**关键风险**：
- Week 1 同时上 ASR 双通道 + RabbitMQ，是最重的一周，需要 Day 1 就开 RabbitMQ 容器
- Week 4 摘要页涉及前端 + 后端 + LLM 三个变量，bug 概率最高，预留 0.5 天缓冲

---

## 9. 风险与应对

| 风险 | 影响 | 应对 | v2 调整 |
|---|---|---|---|
| FunASR 双通道识别率不达标 | 转写质量差 | 调优热词；单通道回退；考虑切换智能语音交互服务 | **v2 关注双通道差异** |
| 百炼 RAG 召回率低 | 推荐不准确 | 优化文档切片；调检索参数；增加 query 改写 | 无 |
| RabbitMQ 部署/运维问题 | MVP 阻塞 | Week 1 Day 1 就启容器；提前准备 Docker Compose | **v2 新增** |
| 摘要生成超时 | 坐席等待 | 5min 后前端推送占位摘要；LLM 流式输出边生成边推 | **v2 新增** |
| WebSocket 频繁断连 | 实时体验差 | 心跳 + 指数退避 + 重连时同 session 续传 | 无 |
| 端到端延迟超 1.5s | 坐席体验差 | 优化流式链路；RAG 触发改为"3 句聚合"减少调用次数 | **v2 强调** |
| Prompt 效果不稳定 | AI 输出波动 | 建测试集；持续迭代 | 无 |

---

## 10. 待办（Open Question 状态更新）

| # | 事项 | 状态 | 影响 | 责任方 |
|---|---|---|---|---|
| 1 | 第三方呼叫中心具体平台 + WebSocket 协议 | **未解** | 适配层实现 | 业务/集成方 |
| 2 | 质检业务规则文档 | 未解 | 二期质检模块 | 业务方 |
| 3 | 知识库初始文档范围与语种 | 未解 | RAG 效果基线 | 运营 |
| 4 | 双声道分离方式 | **v2 决策** | 已假设两条独立流 | — |
| 5 | pgvector 二期必要性 | **v2 决策** | 二期再评估 | 架构 |
| 6 | 摘要 LLM 模型选型 | **v2 待定** | 摘要质量 | 架构（建议 qwen-plus） |
| 7 | 摘要生成的提示词（Prompt） | **v2 待写** | 摘要效果 | 开发者 |

---

## 11. 附录

### 11.1 术语表
（沿用 v1.0，+ 补充：role / seq / is_final / task_record / InMemoryTaskQueue / Agentic RAG）

### 11.2 环境准备清单

| # | 环境/账号 | 用途 | 准备人 | v2 变更 |
|---|---|---|---|---|
| 1 | 阿里云企业账号（智能语音交互） | FunASR API | 运维/负责人 | **+ 双通道配置** |
| 2 | 阿里云企业账号（百炼平台） | RAG + LLM | 运维/负责人 | **+ 摘要能力开通** |
| 3 | PostgreSQL | 数据存储 | 开发者 | 无 |
| 4 | **RabbitMQ 容器** | **异步任务** | **开发者** | **v2 新增** |
| 5 | 百炼控制台知识库 | 知识库 | 开发者 | 无 |
| 6 | 测试录音文件 | Week 5 压测 | 测试人员 | **+ 双声道录音** |

### 11.3 变更记录

| 版本 | 日期 | 变更 | 作者 |
|---|---|---|---|
| v1.0 | 2026-08-xx | 初版设计文档 | — |
| v2.0 | 2026-08-20 | 摘要 P0 化 / 双声道 / RabbitMQ / 砍项 / 补测试矩阵 | Mavis 协助 zhouli |
