"""
sessions.py - 会话管理 REST API
对应 v2.1 设计文档 §4.3.1
"""
from __future__ import annotations
import uuid
from datetime import datetime
from typing import Optional, List, Dict, Set, Tuple
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.models import AssistantSession

router = APIRouter(prefix="/api/v1/assistant/sessions", tags=["sessions"])


# ===== Pydantic schemas =====

class SessionCreateRequest(BaseModel):
    call_id: Optional[str] = Field(None, description="通话 ID（来自话务平台）")
    agent_id: int = Field(..., description="坐席 ID")
    customer_phone: Optional[str] = Field(None, description="客户号码")
    skill_group: Optional[str] = Field(None, description="技能组")


class SessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    session_id: str
    status: str
    start_time: datetime


class SessionUpdateRequest(BaseModel):
    status: Optional[str] = Field(None, description="ACTIVE / CLOSED")


class SessionDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    session_id: str
    call_id: Optional[str]
    agent_id: int
    customer_phone: Optional[str]
    skill_group: Optional[str]
    status: str
    start_time: datetime
    end_time: Optional[datetime]


# ===== 路由 =====

@router.post("", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
async def create_session(
    body: SessionCreateRequest,
    db: AsyncSession = Depends(get_db),
) -> SessionResponse:
    """创建新会话（通话进线时调用）"""
    session_id = body.call_id or str(uuid.uuid4())
    session = AssistantSession(
        session_id=session_id,
        call_id=body.call_id,
        agent_id=body.agent_id,
        customer_phone=body.customer_phone,
        skill_group=body.skill_group,
        status="ACTIVE",
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)
    return SessionResponse(
        session_id=session.session_id,
        status=session.status,
        start_time=session.start_time,
    )


@router.get("", response_model=List[SessionDetail])
async def list_sessions(
    skip: int = 0,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
) -> List[SessionDetail]:
    """会话列表（分页）"""
    from sqlalchemy import select
    result = await db.execute(
        select(AssistantSession).offset(skip).limit(limit).order_by(AssistantSession.start_time.desc())
    )
    sessions = result.scalars().all()
    return [SessionDetail.model_validate(s) for s in sessions]


@router.get("/{session_id}", response_model=SessionDetail)
async def get_session(
    session_id: str,
    db: AsyncSession = Depends(get_db),
) -> SessionDetail:
    """查询会话详情"""
    from sqlalchemy import select
    result = await db.execute(
        select(AssistantSession).where(AssistantSession.session_id == session_id)
    )
    session = result.scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return SessionDetail.model_validate(session)


@router.patch("/{session_id}", response_model=SessionDetail)
async def update_session(
    session_id: str,
    body: SessionUpdateRequest,
    db: AsyncSession = Depends(get_db),
) -> SessionDetail:
    """更新会话（挂断时标记 CLOSED）"""
    from sqlalchemy import select
    from datetime import datetime, timezone
    result = await db.execute(
        select(AssistantSession).where(AssistantSession.session_id == session_id)
    )
    session = result.scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    if body.status is not None:
        session.status = body.status
        if body.status == "CLOSED":
            # DB 列是 TIMESTAMP WITHOUT TIME ZONE，所以用 naive UTC
            session.end_time = datetime.now(timezone.utc).replace(tzinfo=None)
    await db.commit()
    await db.refresh(session)
    return SessionDetail.model_validate(session)
