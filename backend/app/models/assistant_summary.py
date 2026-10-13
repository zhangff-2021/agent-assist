"""
assistant_summary.py - 通话摘要表 ORM
对应 v2.1 设计文档 §3.2.3
v2 新增（PRD P0）

【类型选型（v2.2 修正）】
- id：BigInteger（同 assistant_session）
- todo_items：JSONB（PG 原生，存 List[{item, owner, due}]）
  - 不用跨 dialect 的 JSON：JSONB 支持 GIN 索引，future "按 due 日期查询" 可建索引
  - 不用 TEXT 存 list 字符串：失去 PG 优势

【坐席编辑留底】
- raw_text：LLM 原始输出（永不修改，审计用）
- edited_text：坐席编辑后版本（用于坐席实际归档的版本）
- is_final：坐席是否已点击保存（保存后才计为正式摘要）
"""
from __future__ import annotations
from typing import Optional, List, Dict, Set, Tuple
from datetime import datetime
from sqlalchemy import String, TIMESTAMP, BigInteger, Text, Boolean, Integer, ForeignKey
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func
import sqlalchemy

from app.db.database import Base


class AssistantSummary(Base):
    """通话摘要表"""
    __tablename__ = "assistant_summary"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("assistant_session.session_id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    topic: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # 议题
    customer_needs: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # 客户诉求
    conclusion: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # 结论
    todo_items: Mapped[Optional[list]] = mapped_column(JSONB, nullable=True)  # 待办列表
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)  # LLM 原始输出
    edited_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # 坐席编辑后版本
    is_final: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    llm_model: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    llm_latency_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    summary_task_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, nullable=False, server_default=func.current_timestamp()
    )
    edited_at: Mapped[Optional[datetime]] = mapped_column(TIMESTAMP, nullable=True)

    __table_args__ = (
        sqlalchemy.Index("idx_summary_session", "session_id"),
        sqlalchemy.Index("idx_summary_task", "summary_task_id"),
        {"comment": "通话摘要表"},
    )

    def __repr__(self) -> str:
        return f"<Summary {self.session_id} final={self.is_final}>"
