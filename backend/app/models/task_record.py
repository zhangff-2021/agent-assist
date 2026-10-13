"""
task_record.py - 异步任务追踪表 ORM
对应 v2.1 设计文档 §3.2.4
v2 新增：用于排障和效果评估

【类型选型（v2.2 修正）】
- id：BigInteger（同 assistant_session）
- payload / result：JSONB（PG 原生，存任务入参快照 + 结果）
  - 排障用：能直接 jsonb_path_exists 查某个字段（如 payload.session_id）
  - 效果评估用：能聚合查询（如 AVG((result->>'latency_ms')::int)）

【状态机】
- PENDING：已入队，未消费
- RUNNING：worker 已领取，正在执行
- SUCCESS：成功
- FAILED：失败（已重试 N 次仍失败）
- DEGRADED：降级（如 MQ 不可用，InMemoryTaskQueue 跑完但未持久化）
"""
from __future__ import annotations
from typing import Optional, List, Dict, Set, Tuple
from datetime import datetime
from sqlalchemy import String, TIMESTAMP, BigInteger, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func
import sqlalchemy

from app.db.database import Base


class TaskRecord(Base):
    """异步任务追踪表"""
    __tablename__ = "task_record"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    task_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    queue_name: Mapped[str] = mapped_column(String(50), nullable=False)  # rag / summary / audit
    session_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # PENDING/RUNNING/SUCCESS/FAILED/DEGRADED
    payload: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    result: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, nullable=False, server_default=func.current_timestamp()
    )
    finished_at: Mapped[Optional[datetime]] = mapped_column(TIMESTAMP, nullable=True)

    __table_args__ = (
        sqlalchemy.Index("idx_task_status", "status", "created_at"),
        sqlalchemy.Index("idx_task_session", "session_id"),
        {"comment": "异步任务追踪表"},
    )

    def __repr__(self) -> str:
        return f"<TaskRecord {self.task_id} {self.queue_name} {self.status}>"
