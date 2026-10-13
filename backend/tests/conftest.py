"""
conftest.py - pytest fixtures
"""
from __future__ import annotations
import sys
from pathlib import Path
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport

# 设置 site-packages 路径（因为没有 venv）
SITE_PACKAGES = Path(__file__).resolve().parents[2] / ".site-packages"
if str(SITE_PACKAGES) not in sys.path:
    sys.path.insert(0, str(SITE_PACKAGES))


@pytest_asyncio.fixture(loop_scope="session")
async def client():
    """FastAPI 异步测试客户端（session-scope event loop，避免 SQLAlchemy async engine 跨 loop 复用）"""
    from app.main import app
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as ac:
        yield ac

