"""
test_sessions_api.py - 会话 API 集成测试
对应 v2.1 §4.3.1
注意：需要真实 PostgreSQL；如无 PG 则跳过（IT-01）
"""
from __future__ import annotations
import os
import uuid
import pytest


# 需要真实数据库才能跑
pytestmark_db = pytest.mark.skipif(
    os.environ.get("DB_HOST", "localhost") == "localhost" and not os.environ.get("INTEGRATION_TEST"),
    reason="需要真实 PostgreSQL，设置 INTEGRATION_TEST=1 启用",
)


def _call_id() -> str:
    """生成唯一 call_id（避免 unique 约束冲突）"""
    return f"test_{uuid.uuid4().hex[:12]}"


async def test_create_session(client):
    """POST /api/v1/assistant/sessions"""
    call_id = _call_id()
    body = {
        "call_id": call_id,
        "agent_id": 10086,
        "customer_phone": "13800000001",
        "skill_group": "车险理赔",
    }
    resp = await client.post("/api/v1/assistant/sessions", json=body)
    assert resp.status_code == 201
    data = resp.json()
    assert data["session_id"] == call_id
    assert data["status"] == "ACTIVE"


async def test_get_session(client):
    """GET /api/v1/assistant/sessions/{id}"""
    call_id = _call_id()
    body = {"call_id": call_id, "agent_id": 10086}
    create = await client.post("/api/v1/assistant/sessions", json=body)
    sid = create.json()["session_id"]
    # 查询
    resp = await client.get(f"/api/v1/assistant/sessions/{sid}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["session_id"] == sid
    assert data["agent_id"] == 10086


async def test_get_session_404(client):
    """GET 不存在的 session 返回 404"""
    resp = await client.get("/api/v1/assistant/sessions/nonexistent")
    assert resp.status_code == 404


async def test_patch_session_close(client):
    """PATCH 标记 CLOSED"""
    call_id = _call_id()
    body = {"call_id": call_id, "agent_id": 10086}
    create = await client.post("/api/v1/assistant/sessions", json=body)
    sid = create.json()["session_id"]
    # 关闭
    resp = await client.patch(
        f"/api/v1/assistant/sessions/{sid}",
        json={"status": "CLOSED"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "CLOSED"
    assert data["end_time"] is not None


async def test_chinese_roundtrip(client):
    """中文 skill_group 写入 + 读取完整性（IT-05）"""
    call_id = _call_id()
    body = {
        "call_id": call_id,
        "agent_id": 10087,
        "customer_phone": "13800000002",
        "skill_group": "车险理赔·重疾核保",
    }
    create = await client.post("/api/v1/assistant/sessions", json=body)
    assert create.status_code == 201
    # 读取
    resp = await client.get(f"/api/v1/assistant/sessions/{call_id}")
    assert resp.status_code == 200
    assert resp.json()["skill_group"] == "车险理赔·重疾核保"

