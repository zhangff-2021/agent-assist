"""
test_bailian_client.py - 百炼客户端单测（mock 模式）
"""
from __future__ import annotations
import pytest
from app.services.assistant.bailian_client import (
    BailianClient,
    KnowledgeChunk,
    GenerationResult,
    BailianConfig,
)


# ===== 构造 =====


def test_config_is_mock_when_knowledge_id_contains_mock():
    """knowledge_id 含 'mock' + 无真 api_key → mock 模式（开发期不真发请求）"""
    c = BailianConfig(
        api_key="",  # 无真 key
        workspace_id="ws-mock-0000",
        knowledge_id="idx-mock-0000",
    )
    assert c.is_mock is True


def test_config_is_real_when_knowledge_id_real():
    """knowledge_id 不含 'mock' + 无真 api_key → 真模式（想用真 id 但没配 key，会启动报错）"""
    c = BailianConfig(
        api_key="",
        workspace_id="ws-real-abc",
        knowledge_id="r0t4r2c4ig-real",
    )
    assert c.is_mock is False


def test_config_real_when_api_key_present_even_with_mock_id():
    """有真 api_key 即使 knowledge_id 含 'mock' 也走真模式
    （让 .env 切真 key 后能立即生效，不被旧 .bailian_index.json 卡住）
    """
    c = BailianConfig(
        api_key="sk-real-key",
        workspace_id="ws-real-0001",
        knowledge_id="idx-mock-stale",  # 旧 bootstrap 残留
    )
    assert c.is_mock is False, "api_key 真时应强制真模式"


# ===== Mock 模式：retrieve =====


@pytest.mark.asyncio
async def test_mock_retrieve_returns_synthetic_chunks():
    """mock retrieve 应返回 1-3 个合成 chunk，含 query 关键词"""
    c = BailianConfig(api_key="", workspace_id="ws-mock", knowledge_id="idx-mock-0000")
    client = BailianClient(c)
    chunks = await client.retrieve("车险出险怎么处理？", top_k=3)
    assert 1 <= len(chunks) <= 3
    assert all(isinstance(c, KnowledgeChunk) for c in chunks)
    # mock chunk content 应含 query 中至少一个词
    assert any("车险" in c.content or "出险" in c.content for c in chunks)


@pytest.mark.asyncio
async def test_mock_retrieve_empty_query_returns_empty():
    """空 query 不发请求，直接返回空列表"""
    c = BailianConfig(api_key="", workspace_id="ws-mock", knowledge_id="idx-mock")
    client = BailianClient(c)
    chunks = await client.retrieve("", top_k=3)
    assert chunks == []


# ===== Mock 模式：generate =====


@pytest.mark.asyncio
async def test_mock_generate_echoes_intent():
    """mock generate 应返回一个引用 query 的兜底话术"""
    c = BailianConfig(api_key="", workspace_id="ws-mock", knowledge_id="idx-mock")
    client = BailianClient(c)
    result = await client.generate(
        prompt="客户问：我的车被追尾了怎么办？\n知识：报案SOP",
        system="你是保险坐席助手",
    )
    assert isinstance(result, GenerationResult)
    assert result.text
    assert "追尾" in result.text or "报案" in result.text
    assert result.model  # 应有模型名（哪怕 mock 模式）


# ===== Mock 模式：generate_stream =====


@pytest.mark.asyncio
async def test_mock_generate_stream_yields_chunks():
    """流式生成应该 yield 多个 token"""
    c = BailianConfig(api_key="", workspace_id="ws-mock", knowledge_id="idx-mock")
    client = BailianClient(c)
    parts = []
    async for token in client.generate_stream(prompt="客户问：保单贷款怎么办", system=""):
        parts.append(token)
    assert len(parts) >= 2  # 至少多个 chunk
    full = "".join(parts)
    assert full
