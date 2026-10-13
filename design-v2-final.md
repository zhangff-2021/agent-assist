# 坐席辅助系统技术设计文档 v2.0

> **正式版** · 2026-08-20 需求与设计对齐会议产出
> 配套 PRD：`prd-v0.1.pdf`（已确认进入设计阶段）
> 关联文档：`design-v1-original.docx`（v1.0 原始版）· `design-v2-changelog.md`（v1→v2 变更对照）

---

## 1. 项目概述

### 1.1 项目背景

智能坐席辅助系统旨在为保险公司客服坐席提供 AI 驱动的实时辅助能力，包括实时语音转写、智能知识推荐、意图识别、话术推荐、通话摘要等功能。系统采用 **AI 原生（AI-Native）** 架构，以阿里云 FunASR 作为语音入口，以阿里云百炼平台作为 RAG 引擎和大模型服务，实现"边听边懂、边懂边推"的智能辅助体验。

### 1.2 技术选型总览

| 模块 | 技术选型 | 说明 |
|---|---|---|
| 语音识别(ASR) | 阿里云 FunASR | 双通道并行（坐席流 + 客户流），毫秒级延迟、含口语润色、方言支持 |
| 大语言模型(LLM) | 阿里云百炼 - 通义千问 | 意图识别、知识推荐生成、话术生成、摘要生成 |
| RAG 引擎 | 阿里云百炼 - Knowledge Studio | 企业级知识库检索，支持 Agentic RAG |
| 任务队列 | RabbitMQ | MVP 必选，承载 RAG 异步、摘要异步、审计预留 |
| 后端框架 | FastAPI (Python) | 异步、WS、SSE 友好 |
| 前端框架 | Vue 3 + Element Plus | 双栏布局（左转写 / 右知识+话术） |
| 数据库 | PostgreSQL | 业务数据 + JSONB 存储 AI 返回的复杂结构 |
| 实时通信 | WebSocket | 后端→前端实时消息推送 |

### 1.3 分阶段规划

| 阶段 | 时间 | 核心目标 | 需求覆盖率 | 关键功能 |
|---|---|---|---|---|
| **第一阶段（MVP）** | **5 周** | 跑通核心闭环 | **40%** | 实时双声道转写 / 智能知识推荐（含主动搜索）/ 基础意图识别 / 通话摘要 / 坐席面板 |
| 第二阶段 | 4-6 周 | 业务融合 | 70-80% | SOP 流程导航 / 实时质检 / 用户画像 / 摘要增强 + 工单自动 / 配置后台 |
| 第三阶段 | 持续 | 全面演进 | 100% | 端到端模型 / 数据飞轮 / 全链路监控 |

### 1.4 MVP 需求覆盖明细

| 需求项 | 状态 | 实现方式 | 说明 |
|---|---|---|---|
| 实时双声道转写 | MVP | FunASR 双 channel 并行 | 坐席/客户分别上屏 |
| 智能知识推荐 | MVP | 百炼 Agentic RAG | 边听边推 + 主动搜索 |
| 基础意图识别 | MVP | 百炼 LLM 联合输出 | 通话级 + 句级 |
| 通话摘要（自动生成） | MVP | 百炼 LLM 异步生成 | 挂断后 ≤10s |
| 摘要确认页 | MVP | Vue 页面 + PATCH 接口 | 坐席编辑保存 |
| 坐席主动搜索 | MVP | 百炼 RAG + REST 搜索接口 | 兜底自动推荐 |
| 业务融合 SOP | 二期 | 状态机 | — |
| 实时质检 | 二期 | AC 自动机 | 等业务规则 |
| 用户画像 | 二期 | CRM 联动 | — |
| 工单联动 | 二期 | 工单系统对接 | — |
| 配置管理后台 | 二期 | 自建 | — |

---

## 2. 系统架构

### 2.1 架构全景图

坐席辅助系统采用 **AI 原生（AI-Native）** 现代化架构，划分为四个核心层级，数据从客户的麦克风一路流向坐席的屏幕：

| 层级 | 核心组件 | 职责 |
|---|---|---|
| **语音与感知层**（Voice & Perception） | 阿里云 FunASR（双 client） | 系统的"耳朵"。双通道并行将坐席与客户的实时语音流转化为干净、结构化的文本流。支持流式输出（毫秒级延迟）、智能润色、方言与多语种。 |
| **智能大脑层**（AI Brain & Agentic RAG） | 阿里云百炼（Knowledge Studio + 通义千问） | 系统的"大脑"。负责理解、检索和生成。支持 Agentic RAG（主动式检索）、意图与检索联合建模、流式生成。 |
| **业务与辅助服务层**（Business & Assistant） | FastAPI 后端 + RabbitMQ | 连接 AI 大脑与前端交互。承担会话管理、任务调度、用户画像、流程引擎等非 AI 业务逻辑。 |
| **坐席交互层**（Agent Interaction） | Vue 3 前端 + WebSocket | 系统的"眼睛和手"。通过 WebSocket 接收并渲染 ASR 文本、AI 推荐话术、摘要就绪等事件。 |

### 2.2 核心业务链路

以"客户来电"为例，一通电话的辅助流程如下：

```
1. 进线（话务平台推流）→ 后端建立 session，调 FunASR 双 channel
2. 客户/坐席分别转写 → 流式上屏（带 role 标记，当前说话方高亮）
3. 每 3 句或关键句触发 RAG → 入 rag.queue → 百炼 API → 知识卡片 + 话术
   → 通过 WebSocket 推 AI_ASSIST_UPDATE 到前端
4. （并行）坐席可在面板主动搜索 → POST /search → 立即返回
5. 通话挂断 → 入 summary.queue → 百炼 LLM 生成摘要
   → 推 SUMMARY_READY 事件，前端跳转摘要确认页
6. 坐席编辑摘要 → PATCH /summary → 归档（is_final=true）
```

**v2.1 补充 — 分层渲染设计（满足坐席 1-2s 体感延迟）**：

坐席实时场景下"完整生成话术"通常 3-5s，对坐席体验无意义。设计上把 RAG 输出拆成 **T0~T3 四个时间窗** 分层到达：

| 阶段 | 目标延迟 | 给出什么 | 坐席可操作 |
|---|---|---|---|
| **T0 知识卡** | P95 ≤ 500ms | 检索返回的知识卡（标题/摘要/原文链接） | 立刻能引用卡内条款 |
| **T1 模板话术** | P95 ≤ 800ms | 命中意图模板的预生成骨架句 | 照念第一句 |
| **T2 LLM 首字** | P95 ≤ 1.5s | LLM 流式话术首字 | 开始个性化表达 |
| **T3 LLM 完整** | P95 ≤ 3s | 完整流式话术 | 整段可参考 |

**关键设计**：T0+T1 在 800ms 内即可用（覆盖 80% 场景），T2~T3 后台流式补，**坐席不等 T3**。

**长内容（条款详情、材料清单）由知识卡独立承载，不压进 LLM 话术输出**。话术只承担"短口语化开场 + 引导"，完整信息点开知识卡查看。

**高频意图组合（车险报案+第一现场 SOP 等约 20-30 种）预生成 + 缓存**，命中后 < 100ms 直出，预期覆盖率 70-80%。

### 2.3 架构演进路线

| 阶段 | 架构方案 |
|---|---|
| 第一阶段（当前） | ASR + LLM 分步方案，技术成熟、功能完整、易于调试 |
| 第二阶段（优化体验） | 引入端到端模型（qwen3-audio-realtime-plus）优化非实时场景（摘要、工单），主链路保持 ASR+LLM |
| 第三阶段（全面演进） | 核心交互链路全面切换到端到端模型，原有 ASR 和 LLM 服务作为降级方案 |

### 2.4 降级与可靠性设计

| 故障点 | 降级策略 | 实现 |
|---|---|---|
| FunASR 单通道断连 | 自动重连，3 次失败后该通道标 DEGRADED | 重连 + 心跳 |
| RabbitMQ 不可用 | 任务回退到 FastAPI BackgroundTasks | TaskQueue 接口双实现 |
| 百炼 RAG 超时 | 返回兜底"暂无推荐，请尝试搜索" | 超时 2s 熔断 |
| 百炼摘要超时 | 5min 后允许坐席点击"占位摘要"提交 | 异步轮询 |
| WebSocket 断连 | 前端指数退避重连 | max 5 次 |

---

## 3. 数据模型设计

### 3.1 数据库选型

选用 **PostgreSQL** 作为核心数据库，原因：
- 支持 JSONB 类型，灵活存储 AI 返回的复杂结构数据
- 支持事务和并发控制，满足业务数据一致性要求
- 生态成熟，与 FastAPI / Python 生态集成良好
- 向量检索需求（pgvector）保留至第二阶段评估

### 3.2 核心表结构

#### 3.2.1 坐席辅助会话表（`assistant_session`）

记录每一通电话的辅助会话状态。

```sql
CREATE TABLE assistant_session (
    id              BIGSERIAL PRIMARY KEY,
    session_id      VARCHAR(64) NOT NULL UNIQUE,        -- 会话 ID（自生成 UUID）
    call_id         VARCHAR(64),                       -- 通话 ID（来自话务平台）
    agent_id        BIGINT NOT NULL,                    -- 坐席 ID
    customer_phone  VARCHAR(20),                       -- 客户号码
    skill_group     VARCHAR(50),                       -- 技能组（如"车险理赔"）
    status          VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',  -- ACTIVE / CLOSED
    start_time      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    end_time        TIMESTAMP
);
CREATE INDEX idx_session_call ON assistant_session(call_id);
COMMENT ON TABLE assistant_session IS '坐席辅助会话表';
```

#### 3.2.2 坐席辅助交互记录表（`assistant_interaction_log`）

核心表，记录 ASR 和 RAG 的完整交互过程，用于效果评估和 Bad Case 修复。

```sql
CREATE TABLE assistant_interaction_log (
    id                        BIGSERIAL PRIMARY KEY,
    session_id                VARCHAR(64) NOT NULL,
    role                      VARCHAR(10) NOT NULL,    -- CUSTOMER / AGENT / SYSTEM
    content                   TEXT NOT NULL,            -- ASR 转写结果
    seq                       BIGINT NOT NULL,         -- 句序号（按序回放）
    is_final                  BOOLEAN NOT NULL DEFAULT FALSE,  -- 是否最终句（流式中区分）
    ai_intent                 VARCHAR(50),              -- AI 识别的意图标签
    ai_recommended_knowledge  JSONB,                    -- AI 推荐的知识片段
    ai_generated_reply        TEXT,                     -- AI 生成的推荐话术
    rag_task_id               VARCHAR(64),              -- 关联 rag.queue 任务 ID
    created_at                TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (session_id) REFERENCES assistant_session(session_id) ON DELETE CASCADE
);
CREATE INDEX idx_interaction_session_time ON assistant_interaction_log(session_id, seq);
COMMENT ON TABLE assistant_interaction_log IS '坐席辅助交互记录表';
```

#### 3.2.3 通话摘要表（`assistant_summary`）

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
COMMENT ON TABLE assistant_summary IS '通话摘要表';
```

#### 3.2.4 异步任务追踪表（`task_record`）

```sql
CREATE TABLE task_record (
    id          BIGSERIAL PRIMARY KEY,
    task_id     VARCHAR(64) NOT NULL UNIQUE,    -- 任务 ID（与 MQ 消息 ID 一致）
    queue_name  VARCHAR(50) NOT NULL,           -- rag / summary / audit
    session_id  VARCHAR(64),
    status      VARCHAR(20) NOT NULL,           -- PENDING / RUNNING / SUCCESS / FAILED / DEGRADED
    payload     JSONB,                          -- 任务入参快照
    result      JSONB,                          -- 任务结果
    error       TEXT,
    created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    finished_at TIMESTAMP
);
CREATE INDEX idx_task_status ON task_record(status, created_at);
COMMENT ON TABLE task_record IS '异步任务追踪表';
```

### 3.3 字段说明

| 字段 | 所属表 | 类型 | 说明 |
|---|---|---|---|
| `session_id` | `assistant_session` | VARCHAR(64) | 会话唯一标识（自生成 UUID） |
| `call_id` | `assistant_session` | VARCHAR(64) | 通话 ID（来自话务平台） |
| `agent_id` | `assistant_session` | BIGINT | 坐席 ID，关联 CRM 系统 |
| `customer_phone` | `assistant_session` | VARCHAR(20) | 客户来电号码 |
| `skill_group` | `assistant_session` | VARCHAR(50) | 技能组（用于路由到对应知识库） |
| `status` | `assistant_session` | VARCHAR(20) | ACTIVE（进行中）/ CLOSED（已结束） |
| `role` | `assistant_interaction_log` | VARCHAR(10) | CUSTOMER（客户）/ AGENT（坐席）/ SYSTEM（系统） |
| `seq` | `assistant_interaction_log` | BIGINT | 句序号，按时间顺序单调递增 |
| `is_final` | `assistant_interaction_log` | BOOLEAN | 流式转写中区分中间态与最终态 |
| `content` | `assistant_interaction_log` | TEXT | ASR 转写的文本内容 |
| `ai_intent` | `assistant_interaction_log` | VARCHAR(50) | AI 识别的客户意图标签 |
| `ai_recommended_knowledge` | `assistant_interaction_log` | JSONB | AI 推荐的知识片段，含标题、摘要、来源 |
| `ai_generated_reply` | `assistant_interaction_log` | TEXT | AI 生成的推荐话术 |
| `rag_task_id` | `assistant_interaction_log` | VARCHAR(64) | 关联 rag.queue 异步任务 ID |
| `topic` / `customer_needs` / `conclusion` / `todo_items` | `assistant_summary` | TEXT/JSONB | 摘要四要素 |
| `raw_text` / `edited_text` | `assistant_summary` | TEXT | LLM 原版与坐席编辑后双留底 |
| `llm_model` / `llm_latency_ms` | `assistant_summary` | — | 摘要效果评估用 |

---

## 4. 接口规范

### 4.1 通信协议总览

坐席辅助系统对实时性要求极高，采用 **WebSocket 推送 + RESTful API + 异步任务队列** 的组合方案：

| 通道 | 协议 | 方向 | 用途 |
|---|---|---|---|
| WebSocket（后端→前端） | WS | server push | ASR 文本、AI 推荐、摘要就绪、任务状态 |
| RESTful API | HTTP/JSON | request/response | 会话管理、知识搜索、摘要 CRUD |
| 阿里云 FunASR | WS（双 channel） | client connect | 语音流入口 |
| 阿里云百炼 | HTTP POST + SSE | request/stream | RAG 检索、LLM 生成 |
| RabbitMQ | AMQP | 内部 | 异步任务调度 |

### 4.2 WebSocket 实时消息协议（后端 → 前端）

#### 4.2.1 连接与鉴权
- 连接：`wss://{host}/ws/assistant?session_id={...}&token={...}`
- 鉴权：JWT，token 由坐席登录后端颁发
- 心跳：30s 一次 ping/pong，60s 无响应视为断连
- 重连：前端指数退避，最多 5 次

#### 4.2.2 事件类型清单

| 事件类型 | 触发时机 | 关键字段 |
|---|---|---|
| `SESSION_CREATED` | 通话进线 | `session_id, call_id, agent_id, customer_phone` |
| `ASR_TEXT_UPDATE` | ASR 流式输出 | **`role` (agent/customer)**, `seq, content, is_final, timestamp` |
| **`ASSISTANT_RECOMMENDATION`** | RAG 结果就绪 | `intent, intent_id, intent_name, intent_confidence, knowledge_card, suggested_reply, template_script, suggested_reply_confidence` |
| `SUMMARY_READY` | 摘要生成完成 | `summary_id, topic, customer_needs, conclusion, todo_items, raw_text` |
| `TASK_STATUS` | 异步任务状态变化 | `task_id, queue, status, progress` |
| `SESSION_ENDED` | 通话挂断 | `session_id, end_time, duration_sec` |
| `CONNECT_ERROR` | 连接异常 | `code, message` |

> **v2.2 修正**：早期 v2.0/v2.1 文档里写的是 `AI_ASSIST_UPDATE`，**已废弃**。当前后端真实推 `ASSISTANT_RECOMMENDATION`。前端代码和测试断言（如 `assertion_runner.py`）必须用新事件名。详见 `docs/CHANGELOG.md`。
>
> 注：`QUALITY_ALERT`（实时质检）保留事件位但第二阶段启用，前端暂不处理。

#### 4.2.3 关键事件数据结构示例

**ASR_TEXT_UPDATE（双声道）**：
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

**AI_ASSIST_UPDATE**（v2.2 修正：实际事件名为 `ASSISTANT_RECOMMENDATION`）：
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

**SUMMARY_READY**：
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

**响应**：
```json
{
  "session_id": "call_20260818_001",
  "status": "ACTIVE",
  "start_time": "2026-08-18T10:30:00Z"
}
```

#### 4.3.2 知识搜索接口（P0）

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

#### 4.3.3 摘要接口（P0）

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

#### 4.4.1 阿里云 FunASR（双通道）

| 项 | 说明 |
|---|---|
| 对接服务 | 阿里云智能语音交互 - FunASR |
| 协议 | WebSocket（阿里云标准协议） |
| **通道数** | **2 个**（agent_stream / customer_stream） |
| 模式 | 后端作为 client 主动连接，每条通道单独鉴权 |
| 输入 | 坐席或客户通路的 PCM/16kHz 音频流 |
| 输出 | 实时转写文本流（带口语润色） |
| 关键参数 | `enable_words: true, punctuation: false, 口语润色: 开启` |
| **关键约束** | 两条通道共用同一个 `session_id`，便于回放对齐 |

**FunASR 接入示意**：
```
坐席语音流 ──→ [FunASR Client A] ──┐
                                    ├─→ 转写文本(带 role) ─→ RAG
客户语音流 ──→ [FunASR Client B] ──┘
```

#### 4.4.2 阿里云百炼 RAG 调用

| 项 | 说明 |
|---|---|
| 对接服务 | 阿里云百炼 (Model Studio) |
| 协议 | HTTP POST + SSE 流式响应 |
| Endpoint | `/api/v1/apps/{app_id}/completion` |
| 流式模式 | `stream: true`（**强制开启**，否则失去流式价值） |

**RAG 请求体示例**：
```json
{
  "input": {
    "prompt": "客户说：我上个月做了个微创手术，现在出院了，你们这个百万医疗险能报销吗？需要交什么材料？"
  },
  "parameters": {
    "stream": true,
    "session_id": "call_20260818_001"
  }
}
```

**SSE 流式响应示例**：
```
data: {"choices":[{"delta":{"content":"您好，只要您购买的医疗险在有效期内..."}}]}
data: {"choices":[{"delta":{"content":"您需要准备好出院小结、病理报告和发票原件。"}}]}
data: [DONE]
```

**v2.1 补充 — 检索模式选型**：

| 模式 | 检索延迟 | 准确率 | 适用场景 |
|---|---|---|---|
| **普通 RAG**（单次向量检索） | 200-500ms | 中 | **MVP 首选**，覆盖 80% 意图 |
| **混合检索**（向量+BM25+RRF 融合） | 300-700ms | 中高 | MVP 优化项，错误码/产品型号等精确匹配场景 |
| **Agentic Search**（多轮规划） | 1-5s+ | 高 | **二期评估**，跨文档/多库复杂查询 |

**MVP 决策**：先用**普通 RAG**，Week 2 接入时做小流量 A/B 对比测试，混合检索的 ROI 数据说话，再决定升级到 Agentic。

**v2.1 补充 — 分级流式输出策略**：

按意图复杂度自动选择输出模式，控制首字延迟（TTFT）：

| 模式 | 触发条件 | 输出 token | TTFT (P95) | 完整生成 | 备注 |
|---|---|---|---|---|---|
| **快答** | FAQ / 简单查询 | 50-80 | ≤ 400ms | ≤ 1.5s | 命中模板缓存时 < 100ms |
| **标准** | SOP / 条款解释（默认） | 80-150 | ≤ 500ms | ≤ 2s | 兜底模式 |
| **详细** | 产品对比 / 综合答复 | 150-300 | ≤ 700ms | ≤ 3-4s | 长内容进知识卡，话术不堆字数 |
| **分段流式** | 复杂答复 | 300+ | ≤ 800ms | ≤ 5s（分两段） | LLM 首句先出，剩余内容在卡片"展开"区继续流 |

**关键约束**：
- LLM 选型：默认 `qwen-turbo`（TTFT 快），复杂场景 `qwen-plus`
- Prompt 长度：< 200 tokens
- 输出长度：默认限 150 tokens（避免完整生成久）
- **长内容不压进话术**——落到知识卡独立渲染

#### 4.4.3 RabbitMQ 任务队列

**队列规划**：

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
class TaskQueue(Protocol):
    def enqueue(self, task: Task) -> str: ...           # 入队，返回 task_id
    def register_handler(self, queue: str, handler: Callable): ...

class RabbitMQTaskQueue: ...   # 生产实现
class InMemoryTaskQueue: ...   # 降级实现（MQ 不可用时，基于 FastAPI BackgroundTasks）
```

**降级切换**：启动时检查 RabbitMQ 健康，失败自动用 InMemory。健康检查每 60s 一次，恢复后自动切回。

---

### 4.5 lifespan auto-bootstrap（v2.2 新增 · 产品化）

**目的**：客户拿到部署包就能跑，**不需要手动登录百炼控制台建库**。

**实现位置**：`backend/app/main.py` 的 `lifespan` async context manager。

**启动时序**：

```
[1] init_db()                              # 异步引擎初始化（PG 连通检查）
[2] get_task_queue()                       # InMemoryTaskQueue（默认）
[3] 读 .bailian_index.json                 # 如果存在 → 覆盖 settings.bailian_knowledge_id
    ├─ 存在 → 用其中的 knowledge_id       # 快速路径（30+ 秒 → 1 秒）
    └─ 不存在 → 调 KnowledgeBaseBootstrap.run() 把 knowledge/ 下所有文档建为新 index
        ├─ 成功 → 写 .bailian_index.json，settings.bailian_knowledge_id = new_id
        └─ 失败 → 降级 mock 模式，业务可手动 POST /api/v1/knowledge/bailian/sync 重试
[4] IntentMatcher / BailianClient / RecommendationService 初始化
[5] queue.register_handler(queue_rag, _rag_handler)  # RAG worker 启动
```

**关键开关**：

```env
# .env
BAILIAN_AUTO_BOOTSTRAP=true   # 默认 true
BAILIAN_WORKSPACE_ID=llm-5llsz8d9i2gsx8i1   # 必填
DASHSCOPE_API_KEY=sk-xxxxx    # 必填
```

**手动建库路径**（`POST /api/v1/knowledge/bailian/sync`）：

如果 auto-bootstrap 失败（百炼 API 限流 / 网络问题），可通过 API 重试：

```bash
curl -X POST http://127.0.0.1:8000/api/v1/knowledge/bailian/sync
# → 同步调用 KnowledgeBaseBootstrap.run()
```

**状态文件 `.bailian_index.json`**（写入项目 knowledge/ 目录）：

```json
{
  "knowledge_id": "6huf5odjx4",
  "mode": "real",
  "workspace": "llm-5llsz8d9i2gsx8i1",
  "doc_count": 39,
  "created_at": "2026-09-02T20:00:00Z"
}
```

**为什么必须 auto-bootstrap**：
- 客户部署环境（10 套 / 50 套）不可能让每个客户的运维都登录百炼控制台
- 客户拿到代码 + 知识库文档 = 直接 `uvicorn` 起服务就行
- 失败时降级 mock 模式，避免阻塞主流程

---

### 4.6 /ws/transcript 文本直推端点（v2.2 新增 · 测试友好）

**目的**：端到端测试时绕过 FunASR 协议细节，直接发真实剧本文本触发 RAG。

**端点**：
- `WS /ws/transcript/agent` - 坐席文本直推
- `WS /ws/transcript/customer` - 客户文本直推

**协议**：

```json
{
  "session_id": "sess_xxx",
  "text": "我刚才在 XX 路口被追尾了",
  "is_final": true,
  "seq": 1
}
```

**触发逻辑**：`is_final=true` 时进 RAG 链路（与 ASR 路径同源），`is_final=false` 仅做中间态展示。

**为什么需要这个端点**：
- **真实链路**：PCM 音频流 → FunASR → text → RAG（链路长，FunASR 协议细节待定）
- **测试场景**：用真实剧本 text 直接喂，IntentMatcher 命中**真实剧本文本**（如"我刚被追尾了"），业务断言才能通过
- **业务断言从 0% 提升到 99.1%**的关键就是切到 transcript 端点——PCM 推流走 mock 推 `[mock-customer-N]` 占位文本，IntentMatcher 命中不了

**当前状态**：
- ✅ `/ws/transcript/{role}` 已实现（`backend/app/ws/routes.py`）
- ⏳ `/ws/funasr/{agent,customer}` FunASR 真链路待 Week 2 接入

**关闭方式**（`test-env/scripts/conversation_sim.py`）：

```python
USE_TRANSCRIPT = True   # 默认 True（推荐）
# USE_TRANSCRIPT = False  # 切回 PCM 推流（FunASR 真链路）
```

---

## 5. 页面与交互

### 5.1 页面 1：坐席通话工作台（主页面）

**页面概述**：坐席接听/通话中的主界面，承载实时转写与知识推荐两大核心能力。进入条件：坐席登录后处于通话中（有活跃语音流）。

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

**核心功能组件**：

1. **转写面板**：双声道（坐席 / 客户）实时转写文本，增量滚动上屏；当前说话方高亮；支持最小化。
2. **知识推荐区**：随转写内容实时推送知识卡片（卡片含标题、摘要、来源、置信度）；点击卡片展开详情与引用原文；支持"不感兴趣"收起。
3. **知识搜索框**：坐席手动输入关键词检索知识库，结果列表可点击查看详情（兜底自动推荐）。
4. **通话信息栏**：当前通话标识（客户编号 / 来电号码）、通话时长、静音 / 挂断入口。

**用户交互路径**：接通来电 → 转写自动开始上屏 → 系统按对话实时推送知识卡片 → 坐席查看 / 采纳卡片或主动搜索 → 挂断 → 跳转摘要确认页。

### 5.2 页面 2：通话摘要确认页

**页面概述**：通话结束后展示自动生成的摘要，供坐席确认、编辑与保存。

**布局**：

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
│  [保存]                       │                           │
└──────────────────────────────┴───────────────────────────┘
```

**核心功能组件**：

1. **结构化摘要区**：议题、客户诉求、结论、待办事项，分区块展示，可逐块编辑。
2. **转写回看区**：关联的完整转写记录，支持定位查看（辅助坐席核对摘要）。
3. **操作区**："保存"（归档到通话记录）。

**用户交互路径**：挂断 → 系统自动生成摘要 → 坐席核对 / 编辑 → 点击保存 → 回到通话列表。

### 5.3 页面 3：历史通话记录（P1，本期规划）

**页面概述**：展示已归档通话列表，含转写、摘要，支持检索。
**核心功能组件**：
1. 通话列表（时间、客户、时长、摘要概览）。
2. 通话详情（转写回放 + 摘要 + 知识推荐记录）。

### 5.4 页面 4：运营知识库管理页（P1，本期规划）

**页面概述**：运营人员上传/管理知识文档，供 RAG 检索。
**核心功能组件**：
1. 文档上传（格式：PDF / Word / Markdown，走百炼知识库）。
2. 文档列表与状态管理（启用 / 停用 / 版本）。

---

## 6. 非功能需求

| 类别 | 要求 |
|---|---|
| **性能（v2.1 拆分为 T0~T3 分层指标，详见下表）** | 转写增量上屏低延迟（P50 ≤ 800ms）；WebSocket 长连接稳定，断线重连；消息队列削峰（RabbitMQ） |
| **安全** | 通话语音流与转写文本属敏感数据，传输加密；凭据不硬编码；权限按角色隔离 |
| **可用性** | 转写/推荐服务单点故障不影响通话录音落地；支持服务降级（推荐服务不可用，转写仍可用；MQ 不可用自动切到 InMemory） |
| **可观测** | 全链路日志（[DEBUG] 规范）、调用链追踪、关键指标监控、task_record 任务追踪表 |
| **部署** | Docker 化；生产基于 K8s 蓝绿部署 |

**v2.1 性能分层指标**（坐席实时场景，**1-2s 体感延迟**为关键约束）：

| 阶段 | 指标 | P50 | P95 | 说明 |
|---|---|---|---|---|
| **T0** | 知识卡返回（仅检索，无 LLM 生成） | ≤ 200ms | ≤ 500ms | 走普通 RAG，命中缓存 < 100ms |
| **T1** | 模板话术出骨架 | ≤ 300ms | ≤ 800ms | 命中预生成缓存 < 100ms |
| **T2** | LLM 流式话术首字（TTFT） | ≤ 400ms | ≤ 1.5s | qwen-turbo + 限长 prompt |
| **T3** | LLM 流式话术完整 | — | ≤ 3s | **不阻塞坐席**，仅作背景流 |
| — | 转写上屏延迟 | ≤ 500ms | ≤ 800ms | FunASR 双通道 |
| — | 摘要生成耗时 | ≤ 5s | ≤ 10s | 通话挂断后异步 |
| — | WebSocket 断连率 | — | < 0.1% | 重连 + 心跳 |

**核心约束**：T0+T1 在 800ms 内给到坐席，**坐席不等 T3** 就能开始用。完整话术作为参考，边生成边显示。

**降级策略**：
- 检索超时（>2s）→ 返回兜底"暂无推荐，请尝试搜索"，不卡坐席
- 模板缓存未命中 → 走 LLM 流式（不阻塞 T0+T1 中的 T0）
- LLM 失败 → 知识卡仍正常显示，仅话术缺失

---

## 7. 测试项清单

> 按"先写测试项再写代码"的工程实践，本节列出 MVP 阶段的完整测试矩阵，作为后续 TDD 落地的索引。

### 7.1 模块测试（单元）

| ID | 测试目标 | 用例 | 期望 |
|---|---|---|---|
| UT-01 | FunASR 双通道并发 | 同时推坐席+客户 PCM 流 | 两条流独立转写，role 标记正确 |
| UT-02 | RAG 触发器 | 推入 3 句客户文本 | rag.queue 收到 1 条消息，task_record 落库 |
| UT-03 | 摘要生成 | 推入完整转写文本 | 摘要 P95 ≤ 10s，含四要素 |
| UT-04 | TaskQueue 抽象 | mock MQ 不可用 | 自动切到 InMemory 实现 |
| UT-05 | 搜索接口 | `query="微创手术 报销"` | 返回 top-5 知识卡，按 score 倒序 |
| UT-06 | 摘要保存 | PATCH /summary 含 `is_final=true` | 数据库更新，session 关联 |

### 7.2 集成测试

| ID | 测试场景 | 验证 |
|---|---|---|
| IT-01 | 完整通话生命周期 | 进线→转写→RAG→搜索→挂断→摘要→保存 全链路通 |
| IT-02 | MQ 故障降级 | 杀掉 RabbitMQ 容器，10s 内切换到 InMemory |
| IT-03 | FunASR 单通道断连 | 关闭坐席通道，客户通道持续转写不中断 |
| IT-04 | 摘要超时兜底 | mock 百炼摘要 5min 未响应，前端收到占位提示 |

### 7.3 业务测试

| ID | 案例 | 验证点 |
|---|---|---|
| BT-01 | 车险理赔报案 | 意图=车险理赔 / 推荐 SOP 文档 / 话术匹配 / 摘要含"报案" |
| BT-02 | 健康险理赔咨询 | 意图=医疗险理赔 / 推荐材料清单 / 话术合规 / 摘要含"理赔材料" |
| BT-03 | 退保与保全变更 | 意图=退保 / 推荐挽留话术 / 摘要含"退保" |
| BT-04 | 摘要质量 | 三个案例的 LLM 摘要均能通过坐席编辑后保存（编辑率 < 30%） |

### 7.4 性能测试（v2.1 分层指标）

| ID | 指标 | 目标 | 备注 |
|---|---|---|---|
| PT-01 | 转写上屏延迟 P50 | ≤ 500ms | FunASR 双通道 |
| PT-02 | 转写上屏延迟 P95 | ≤ 800ms | — |
| **PT-03** | **T0 知识卡返回 P95** | **≤ 500ms** | 检索 API 单独测 |
| **PT-04** | **T1 模板话术出骨架 P95** | **≤ 800ms** | 缓存命中 < 100ms |
| **PT-05** | **T2 LLM 流式首字（TTFT）P95** | **≤ 1.5s** | qwen-turbo |
| **PT-06** | **T3 LLM 完整话术 P95** | **≤ 3s** | 不阻塞坐席 |
| **PT-07** | **T0+T1 端到端 P95** | **≤ 1s** | 关键体感指标 |
| PT-08 | 摘要生成耗时 P95 | ≤ 10s | 通话挂断后异步 |
| PT-09 | 模板缓存命中率 | ≥ 70% | 高频意图预生成 |
| PT-10 | RAG 检索超时熔断 | < 0.1% | 超 2s 走兜底 |

---

## 8. 开发时间表（5 周单人全栈）

| 周次 | 核心任务 | 产出 / 里程碑 |
|---|---|---|
| **Week 1** 基建 + ASR 双通道 | FastAPI 骨架 / PG 建表（含 4 张 v2 表）/ FunASR 双 channel 接入 / RabbitMQ 部署 + TaskQueue 抽象 | **M1**: 系统能"听懂"双声道人说话 |
| **Week 2** 大脑接入（百炼 RAG） | 百炼知识库 + API 调通 / ASR→RAG 链路 / rag.queue 任务 / SSE 解析 / 入库 | **M2**: 系统能"查资料"并异步思考 |
| **Week 3** 实时通信 + 前端 | WebSocket 服务端 / RAG 推送 / Vue 坐席面板（左转写/右知识卡）/ 主动搜索框 / 联调 | **M3**: AI 结果实时显示，含双声道 |
| **Week 4** 摘要 + 业务闭环 | summary.queue + Summary worker / 摘要确认页 / 通话生命周期联调 / 进线→辅助→挂断→摘要 | **M4**: 完整可交互 MVP 跑通 |
| **Week 5** 压测 + Bad Case | 真实录音回放 / 端到端延迟验证 / 性能调优 / 摘要质量评估 / Bug 修复 | **M5**: 可内测，端到端 ≤ 1.5s |

**关键风险节点**：
- Week 1 同时上 ASR 双通道 + RabbitMQ，是最重的一周，需要 Day 1 就开 RabbitMQ 容器
- Week 4 摘要页涉及前端 + 后端 + LLM 三个变量，bug 概率最高，预留 0.5 天缓冲

---

## 9. 风险与应对

| 风险 | 影响 | 应对措施 |
|---|---|---|
| FunASR 双通道识别率不达标 | 转写质量差 | 调优热词；单通道回退；考虑切换智能语音交互服务 |
| 百炼 RAG 检索召回率低 | 推荐不准确 | 优化知识库文档质量；调整切片策略和检索参数 |
| RabbitMQ 部署/运维问题 | MVP 阻塞 | Week 1 Day 1 就启容器；提前准备 Docker Compose |
| 摘要生成超时 | 坐席等待 | 5min 后前端推送占位摘要；LLM 流式输出边生成边推 |
| 端到端延迟过高 | 坐席体验差 | 优化流式处理链路；减少不必要的串行调用；RAG 触发改为"3 句聚合" |
| WebSocket 连接不稳定 | 实时推送中断 | 心跳 + 指数退避 + 重连时同 session 续传 |
| Prompt 效果不稳定 | AI 输出质量波动 | 建立 Prompt 测试集；持续迭代优化 |

---

## 10. 待办（Open Question）

| # | 事项 | 状态 | 影响 | 依赖方 |
|---|---|---|---|---|
| 1 | 第三方呼叫中心具体平台 + WebSocket 协议 | 未解 | 适配层实现 | 业务 / 集成方 |
| 2 | 质检业务规则文档 | 未解 | 二期质检模块 | 业务方 |
| 3 | 知识库初始文档范围与语种 | 未解 | RAG 效果基线 | 运营 |
| 4 | 双声道分离方式 | 已决策（两条独立流） | FunASR 双 channel | — |
| 5 | pgvector 二期必要性 | 已决策（二期评估） | 架构 | 架构 |
| 6 | 摘要 LLM 模型选型 | 待定 | 摘要质量 | 架构（建议 qwen-plus） |
| 7 | 摘要生成的提示词（Prompt） | 待写 | 摘要效果 | 开发者 |
| **8** | **RAG 检索模式选型（普通 vs 混合 vs Agentic Search）** | **待定（v2.1 新增）** | 准确率 vs 延迟 trade-off | 架构（Week 2 A/B 测试） |
| **9** | **RAG 生成模型选型（qwen-turbo vs qwen-plus vs qwen-max）** | **待定（v2.1 新增）** | TTFT 与话术质量平衡 | 架构（Week 2 压测） |
| **10** | **高频意图模板清单（车险报案、健康险理赔、退保等 20-30 种）** | **待梳理（v2.1 新增）** | 缓存命中率、坐席体感延迟 | 业务 + 开发者（Week 1 末） |

---

## 11. 附录

### 11.1 术语表

| 术语 | 全称 | 说明 |
|---|---|---|
| ASR | Automatic Speech Recognition | 自动语音识别，将语音转为文本 |
| LLM | Large Language Model | 大语言模型 |
| RAG | Retrieval-Augmented Generation | 检索增强生成 |
| Agentic RAG | Agentic RAG 4.0 | 百炼平台的主动式检索能力 |
| SOP | Standard Operating Procedure | 标准作业程序 |
| SSE | Server-Sent Events | 服务器推送事件流 |
| WebSocket | WebSocket Protocol | 全双工通信协议 |
| JSONB | JSON Binary | PostgreSQL 的二进制 JSON 存储格式 |
| MVP | Minimum Viable Product | 最小可行性产品 |
| UAT | User Acceptance Testing | 用户验收测试 |
| **role** | — | **v2 新增**，标识转写来源是坐席（agent）还是客户（customer） |
| **seq** | — | **v2 新增**，句序号，便于按序回放 |
| **is_final** | — | **v2 新增**，流式转写中区分中间态与最终态 |
| **task_record** | — | **v2 新增**，异步任务追踪表，用于排障和效果评估 |
| **InMemoryTaskQueue** | — | **v2 新增**，RabbitMQ 不可用时的降级实现 |
| **TTFT** | Time To First Token | **v2.1 新增**，流式 LLM 第一个字返回时间，是坐席体感延迟的核心指标 |
| **T0 / T1 / T2 / T3** | — | **v2.1 新增**，分层渲染四阶段：知识卡 → 模板话术 → LLM 首字 → LLM 完整 |
| **分级流式输出** | — | **v2.1 新增**，按意图复杂度自动选择快答/标准/详细/分段四种模式 |
| **预生成缓存** | — | **v2.1 新增**，高频意图组合（车险报案+第一现场 SOP 等）提前生成话术缓存，命中 < 100ms |
| **模板兜底** | — | **v2.1 新增**，LLM 失败/超时时，知识卡 + 模板话术仍可用，不阻塞坐席 |

### 11.2 环境准备清单

| # | 环境/账号 | 用途 | 准备人 |
|---|---|---|---|
| 1 | 阿里云企业账号（智能语音交互） | FunASR API 调用（双通道配置） | 运维/负责人 |
| 2 | 阿里云企业账号（百炼平台） | RAG 和 LLM 服务（含摘要能力） | 运维/负责人 |
| 3 | PostgreSQL 数据库 | 数据存储 | 开发者 |
| 4 | **RabbitMQ 容器** | **异步任务队列** | 开发者 |
| 5 | 百炼控制台知识库 | 上传测试文档 | 开发者 |
| 6 | 测试录音文件 | Week 5 压测（双声道） | 测试人员 |

### 11.3 变更记录

| 版本 | 日期 | 变更摘要 |
|---|---|---|
| v1.0 | 2026-08-xx | 初版设计文档 |
| **v2.0** | **2026-08-20** | **摘要 P0 化 / 双声道 / RabbitMQ 必选 / 砍 pgvector 与锦上添花项 / 补测试矩阵 / 调整 5 周排期** |
| **v2.1** | **2026-08-27** | **性能指标分层 T0~T3（满足坐席 1-2s 体感延迟）/ 分级流式输出策略 / 知识卡与话术分工 / 预生成缓存 / 新增 3 条 Open Question（检索模式、模型选型、高频意图模板清单）** |
| **v2.2** | **2026-09-02** | **lifespan auto-bootstrap（产品化：客户拿到部署包就能跑，不用登录百炼控制台建库）/ `/ws/transcript` 端点（测试友好，绕过 FunASR 协议细节）/ 事件名修正（`AI_ASSIST_UPDATE` → `ASSISTANT_RECOMMENDATION`）/ 业务断言 fuzzy match + partial pass / Python 3.13 + PG 16.15 模型统一 BigInteger+JSONB / 路径迁移 `G:\workspace\agent-assist` → `D:\minimax-workspace\projects\transfer-20260901\agent-assist`** |

> 完整修订对照见 `design-v2-changelog.md` 和 `docs/CHANGELOG.md`。
