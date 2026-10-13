-- 坐席辅助系统 - 数据库初始化脚本
-- 对应 v2.1 设计文档 §3 数据模型
-- 用法：psql -U postgres -d agent_assist -f init_db.sql

-- 启用扩展（如需）
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ===========================================
-- 1. 坐席辅助会话表 (assistant_session)
-- ===========================================
CREATE TABLE IF NOT EXISTS assistant_session (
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
CREATE INDEX IF NOT EXISTS idx_session_call ON assistant_session(call_id);
CREATE INDEX IF NOT EXISTS idx_session_status ON assistant_session(status);
COMMENT ON TABLE assistant_session IS '坐席辅助会话表';

-- ===========================================
-- 2. 坐席辅助交互记录表 (assistant_interaction_log)
-- ===========================================
CREATE TABLE IF NOT EXISTS assistant_interaction_log (
    id                          BIGSERIAL PRIMARY KEY,
    session_id                  VARCHAR(64) NOT NULL,
    role                        VARCHAR(10) NOT NULL,    -- CUSTOMER / AGENT / SYSTEM
    content                     TEXT NOT NULL,            -- ASR 转写结果
    seq                         BIGINT NOT NULL,         -- 句序号
    is_final                    BOOLEAN NOT NULL DEFAULT FALSE,
    ai_intent                   VARCHAR(50),              -- AI 识别的客户意图标签
    ai_recommended_knowledge    JSONB,                    -- AI 推荐的知识片段
    ai_generated_reply          TEXT,                     -- AI 生成的推荐话术
    rag_task_id                 VARCHAR(64),              -- 关联 rag.queue 任务 ID
    created_at                  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (session_id) REFERENCES assistant_session(session_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_interaction_session_time ON assistant_interaction_log(session_id, seq);
CREATE INDEX IF NOT EXISTS idx_interaction_rag_task ON assistant_interaction_log(rag_task_id);
COMMENT ON TABLE assistant_interaction_log IS '坐席辅助交互记录表';

-- ===========================================
-- 3. 通话摘要表 (assistant_summary) - v2 新增
-- ===========================================
CREATE TABLE IF NOT EXISTS assistant_summary (
    id                BIGSERIAL PRIMARY KEY,
    session_id        VARCHAR(64) NOT NULL UNIQUE,
    topic             TEXT,                          -- 议题
    customer_needs    TEXT,                          -- 客户诉求
    conclusion        TEXT,                          -- 结论
    todo_items        JSONB,                         -- 待办列表 [{item, owner, due}]
    raw_text          TEXT NOT NULL,                 -- LLM 原始输出
    edited_text       TEXT,                          -- 坐席编辑后的版本
    is_final          BOOLEAN NOT NULL DEFAULT FALSE,
    llm_model         VARCHAR(50),                   -- 使用的模型版本
    llm_latency_ms    INTEGER,                       -- 摘要生成耗时
    summary_task_id   VARCHAR(64),                   -- 关联 summary.queue 任务 ID
    created_at        TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    edited_at         TIMESTAMP,
    FOREIGN KEY (session_id) REFERENCES assistant_session(session_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_summary_session ON assistant_summary(session_id);
CREATE INDEX IF NOT EXISTS idx_summary_task ON assistant_summary(summary_task_id);
COMMENT ON TABLE assistant_summary IS '通话摘要表';

-- ===========================================
-- 4. 异步任务追踪表 (task_record) - v2 新增
-- ===========================================
CREATE TABLE IF NOT EXISTS task_record (
    id          BIGSERIAL PRIMARY KEY,
    task_id     VARCHAR(64) NOT NULL UNIQUE,    -- 任务 ID（与 MQ 消息 ID 一致）
    queue_name  VARCHAR(50) NOT NULL,           -- rag / summary / audit
    session_id  VARCHAR(64),
    status      VARCHAR(20) NOT NULL,           -- PENDING/RUNNING/SUCCESS/FAILED/DEGRADED
    payload     JSONB,                          -- 任务入参快照
    result      JSONB,                          -- 任务结果
    error       TEXT,
    created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    finished_at TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_task_status ON task_record(status, created_at);
CREATE INDEX IF NOT EXISTS idx_task_session ON task_record(session_id);
COMMENT ON TABLE task_record IS '异步任务追踪表';

-- ===========================================
-- 完成
-- ===========================================
\echo '✓ 数据库表创建完成（4 张表）'
