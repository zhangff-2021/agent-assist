-- assistant_session
CREATE TABLE IF NOT EXISTS assistant_session (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id VARCHAR(64) NOT NULL UNIQUE,
    call_id VARCHAR(64),
    agent_id BIGINT NOT NULL,
    customer_phone VARCHAR(32),
    skill_group VARCHAR(64),
    status VARCHAR(16) NOT NULL DEFAULT 'ACTIVE',
    start_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    end_time TIMESTAMP
);

-- assistant_interaction_log
CREATE TABLE IF NOT EXISTS assistant_interaction_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id VARCHAR(64) NOT NULL,
    role VARCHAR(16) NOT NULL,
    content TEXT NOT NULL,
    seq INTEGER NOT NULL,
    is_final INTEGER NOT NULL DEFAULT 1,
    ai_intent VARCHAR(64),
    ai_recommended_knowledge TEXT,
    ai_generated_reply TEXT,
    rag_task_id VARCHAR(64),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- assistant_summary
CREATE TABLE IF NOT EXISTS assistant_summary (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id VARCHAR(64) NOT NULL UNIQUE,
    topic VARCHAR(256),
    raw_text TEXT,
    edited_text TEXT,
    todo_items TEXT,
    is_final INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    edited_at TIMESTAMP
);

-- task_record
CREATE TABLE IF NOT EXISTS task_record (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id VARCHAR(64) NOT NULL UNIQUE,
    queue_name VARCHAR(64) NOT NULL,
    session_id VARCHAR(64),
    status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    payload TEXT,
    result TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    started_at TIMESTAMP,
    finished_at TIMESTAMP,
    error TEXT
);
