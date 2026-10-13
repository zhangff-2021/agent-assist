"""
assistant_session.py - 坐席辅助会话表 ORM
对应 v2.1 设计文档 §3.2.1

【主键 BigInteger 选型（v2.2 修正）】
- 字段：id, agent_id 用 BigInteger
- 不使用 Integer：虽然 int32 (2.1B) 上限短期不会达到，但生产规范统一 BigInteger
  避免后续迁移（特别是从 PG 迁到其他 dialect 时 int32 / int64 不一致会出问题）
- 跨 dialect 兼容：BigInteger 在 PG = bigint, MySQL = bigint, SQLite = integer（自动适配）
- 历史：v2.0/v2.1 阶段用 Integer，v2.2 统一改 BigInteger
"""
from __future__ import annotations
from typing import Optional, List, Dict, Set, Tuple
from datetime import datetime
from sqlalchemy import String, TIMESTAMP, BigInteger
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func
import sqlalchemy

from app.db.database import Base


class AssistantSession(Base):
    """坐席辅助会话表"""
    __tablename__ = "assistant_session"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    call_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    agent_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    customer_phone: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    skill_group: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE", server_default="ACTIVE")
    start_time: Mapped[datetime] = mapped_column(
        TIMESTAMP, nullable=False, server_default=func.current_timestamp()
    )
    end_time: Mapped[Optional[datetime]] = mapped_column(TIMESTAMP, nullable=True)

    __table_args__ = (
        sqlalchemy.Index("idx_session_call", "call_id"),
        sqlalchemy.Index("idx_session_status", "status"),
        {"comment": "坐席辅助会话表"},
    )

    def __repr__(self) -> str:
        return f"<AssistantSession {self.session_id} status={self.status}>"
