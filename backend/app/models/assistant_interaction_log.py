"""
assistant_interaction_log.py - 坐席辅助交互记录表 ORM
对应 v2.1 设计文档 §3.2.2
记录 ASR 转写 + RAG 推荐的完整过程

【类型选型（v2.2 修正）】
- id / seq：BigInteger（同 assistant_session，主键用 BigInteger）
- ai_recommended_knowledge：JSONB（PG 原生）
  - 不用跨 dialect 的 JSON：JSONB 在 PG 有 GIN 索引、原生查询函数（jsonb_path_exists / @>）
  - 不用 TEXT 存 JSON 字符串：失去所有 PG JSON 优势
  - 跨 dialect 兼容：JSONB 在 PG = jsonb，其他 dialect 暂不支持（项目定位 PG-only）

【ASR 转写完整性】
- is_final 字段：流式转写中区分中间态与最终态
- RAG 触发只在 is_final=True 时，避免重复触发
"""
from __future__ import annotations
from typing import Optional, List, Dict, Set, Tuple
from datetime import datetime
from sqlalchemy import String, TIMESTAMP, BigInteger, Text, Boolean, ForeignKey
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func
import sqlalchemy

from app.db.database import Base


class AssistantInteractionLog(Base):
    """坐席辅助交互记录表"""
    __tablename__ = "assistant_interaction_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("assistant_session.session_id", ondelete="CASCADE"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String(10), nullable=False)  # CUSTOMER / AGENT / SYSTEM
    content: Mapped[str] = mapped_column(Text, nullable=False)
    seq: Mapped[int] = mapped_column(BigInteger, nullable=False)  # 句序号
    is_final: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    ai_intent: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    ai_recommended_knowledge: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    ai_generated_reply: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    rag_task_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, nullable=False, server_default=func.current_timestamp()
    )

    __table_args__ = (
        sqlalchemy.Index("idx_interaction_session_time", "session_id", "seq"),
        sqlalchemy.Index("idx_interaction_rag_task", "rag_task_id"),
        {"comment": "坐席辅助交互记录表"},
    )

    def __repr__(self) -> str:
        return f"<InteractionLog {self.session_id} seq={self.seq} role={self.role}>"
