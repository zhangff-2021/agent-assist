"""
config.py - 应用配置
基于 pydantic-settings，从 .env 读

【DATABASE_URL_OVERRIDE 字段设计（v2.2 新增）】
- 字段名：database_url_override
- 默认值：""（空）
- 行为：
  - 留空 → 用 db_host/db_port/db_user/db_password/db_name 字段拼 postgresql+asyncpg URL
  - 非空 → 直接用此 URL（如 sqlite+aiosqlite:///D:/.../test.db）
- 用途：
  - 临时切到 SQLite 跑本地开发 / 单元测试 / 离线 Demo
  - 不推荐生产环境用 SQLite（无并发写、无 JSONB）
- 切换方式：编辑 .env 的 DATABASE_URL_OVERRIDE 字段
  - 切到 SQLite：DATABASE_URL_OVERRIDE=sqlite+aiosqlite:///D:/.../test.db
  - 切回 PG：注释或删掉这行

【BAILIAN_AUTO_BOOTSTRAP 开关（v2.2 新增 · 产品化）】
- 字段名：bailian_auto_bootstrap
- 默认值：True
- 行为（详见 main.py lifespan）：
  - True → 启动时如果 .bailian_index.json 不存在，自动调 KnowledgeBaseBootstrap.run() 建库
  - False → 跳过，依赖 .bailian_index.json 已存在
- 关闭场景：手动管理百炼知识库的客户（不希望系统自动覆盖）
"""
from __future__ import annotations
import os
from typing import Literal, Optional, List, Dict, Set, Tuple
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """全局配置（单例）"""

    # ===== 数据库 URL 覆盖（可选） =====
    # 优先用 DATABASE_URL 整体覆盖；不填时从 db_* 字段拼 postgresql+asyncpg
    database_url_override: str = ""
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ===== 应用 =====
    app_env: Literal["development", "staging", "production"] = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    app_debug: bool = True
    app_log_level: str = "INFO"

    # ===== 数据库 =====
    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "agent_assist"
    db_user: str = "postgres"
    db_password: str = "postgres"

    @property
    def database_url(self) -> str:
        # 优先用整体 DATABASE_URL 覆盖（用于切到 SQLite / 测试库等）
        if self.database_url_override:
            return self.database_url_override
        return (
            f"postgresql+asyncpg://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )

    # ===== RabbitMQ =====
    mq_host: str = "localhost"
    mq_port: int = 5672
    mq_user: str = "guest"
    mq_password: str = "guest"
    mq_vhost: str = "/"

    @property
    def rabbitmq_url(self) -> str:
        return (
            f"amqp://{self.mq_user}:{self.mq_password}"
            f"@{self.mq_host}:{self.mq_port}/"
        )

    # ===== FunASR =====
    funasr_agent_ws_url: str = "wss://dashscope.aliyuncs.com/api-ws/v1/inference"
    funasr_customer_ws_url: str = "wss://dashscope.aliyuncs.com/api-ws/v1/inference"
    funasr_api_key: str = ""
    funasr_model: str = "paraformer-realtime-v1"  # dashscope 平台可用（probe 验证）
    agent_assist_api_key: str = ""
    agent_assist_password: str = ""

    # ===== 百炼 RAG/LLM =====
    dashscope_api_key: str = ""
    bailian_app_id: str = ""

    # ===== 知识库 =====
    # 本地文档目录（客户通过我们界面管理）
    knowledge_dir: str = "D:/minimax-workspace/projects/transfer-20260901/agent-assist/knowledge"
    # 百炼 index 状态文件（启动时读这里覆盖 bailian_knowledge_id）
    bailian_index_state_path: str = "D:/minimax-workspace/projects/transfer-20260901/agent-assist/knowledge/.bailian_index.json"

    # ===== Redis =====
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_db: int = 0
    redis_password: str = ""

    # ===== 降级 =====
    task_queue_fallback: Literal["inmemory", "rabbitmq"] = "inmemory"

    # ===== 队列定义 =====
    queue_rag: str = "rag.queue"
    queue_summary: str = "summary.queue"
    queue_audit: str = "audit.queue"

    # ===== 意图模板 =====
    intent_templates_path: str = "D:/minimax-workspace/projects/transfer-20260901/agent-assist/intent-templates.json"

    # ===== 阿里云百炼 =====
    bailian_workspace_id: str = "ws-mock-0000"
    bailian_knowledge_id: str = "idx-mock-0000"
    bailian_chat_model: str = "qwen-turbo"
    bailian_request_timeout: float = 8.0
    bailian_retrieve_cache_ttl: float = 8.0
    bailian_retrieve_cache_size: int = 256
    # 自动建库：启动时如果 .bailian_index.json 不存在，则调用百炼 create_knowledge_base
    # 把 knowledge/ 下所有文档建为新 index，持久化 knowledge_id。
    # 默认开启（产品化要求：用户无需登录百炼控制台手动建库）。
    # 关闭：BAILIAN_AUTO_BOOTSTRAP=false
    bailian_auto_bootstrap: bool = True
    # mock 模式下模拟网络延迟（秒），给 RAG 链路做"接近真实"的时延基线
    # retrieve ~0.4s, generate TTFT ~0.8s（参考真实百炼北京地域 + qwen-plus）
    mock_retrieve_delay: float = 0.0
    mock_generate_delay: float = 0.0
    # mock 模式下 FunASR 转写推理时延（秒），模拟 DashScope 实时 ASR 一句 final 的耗时
    # ~300ms 是 SenseVoice 实时 ASR 的 P50 final 延迟
    funasr_mock_delay: float = 0.3


# 单例
settings = Settings()
