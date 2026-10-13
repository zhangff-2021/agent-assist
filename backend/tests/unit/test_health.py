"""
test_health.py - 健康检查测试
UT-01（v2.1 §7.1）
"""
from __future__ import annotations
import pytest


async def test_health_returns_ok(client):
    """GET /health 返回 ok"""
    resp = await client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert "env" in data
    assert "version" in data


async def test_root_returns_info(client):
    """GET / 返回服务信息"""
    resp = await client.get("/")
    assert resp.status_code == 200
    data = resp.json()
    assert "坐席辅助系统" in data["name"]
    assert data["docs"] == "/docs"
