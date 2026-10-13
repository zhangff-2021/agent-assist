"""
database.py - 异步 SQLAlchemy 引擎 + Session
"""
from __future__ import annotations
from typing import AsyncGenerator, Optional, List, Dict, Set, Tuple
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings


class Base(DeclarativeBase):
    """ORM 基类"""
    pass


# 异步引擎
engine = create_async_engine(
    settings.database_url,
    echo=settings.app_debug,
    pool_size=10,
    max_overflow=20,
    pool_pre_ping=True,
)

# Session 工厂
AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI 依赖注入：每个请求一个 Session"""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db() -> None:
    """初始化数据库（创建所有表）"""
    async with engine.begin() as conn:
        from app.models import (  # noqa
            AssistantSession,
            AssistantInteractionLog,
            AssistantSummary,
            TaskRecord,
        )
        await conn.run_sync(Base.metadata.create_all)


async def close_db() -> None:
    """关闭引擎"""
    await engine.dispose()
