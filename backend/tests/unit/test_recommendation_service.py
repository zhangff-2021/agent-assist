"""
test_recommendation_service.py - RecommendationService 集成测
"""
from __future__ import annotations
import json
import pytest
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Set, Tuple

from app.services.assistant.recommendation_service import RecommendationService, RecommendationOutcome
from app.services.assistant.intent_matcher import IntentMatcher
from app.services.assistant.template_reply import TemplateReplyProvider, AssistantRecommendation
from app.services.assistant.bailian_client import (
    BailianClient, BailianConfig, KnowledgeChunk, GenerationResult,
)
from app.services.queue.inmemory_queue import InMemoryTaskQueue
from app.services.queue.task_queue import Task


# ===== Fixtures =====


SAMPLE_TEMPLATES = {
    "version": "test",
    "intents": [
        {
            "id": "INT-CAR-001",
            "category": "车险",
            "name": "车险出险报案（第一现场）",
            "priority": "P0",
            "trigger_keywords": ["出险", "事故", "撞了", "追尾"],
            "template_script": {
                "opening": "您好，{先生/女士}，非常理解您现在的心情。",
                "main": "请问事故发生的时间、地点？",
                "closing": "查勘员 30 分钟内联系您。",
            },
            "knowledge_card": {
                "title": "车险第一现场报案标准 SOP",
                "key_points": ["核实保单号", "保护现场"],
            },
        },
    ],
}


@pytest.fixture
def templates_path(tmp_path):
    p = tmp_path / "templates.json"
    p.write_text(json.dumps(SAMPLE_TEMPLATES, ensure_ascii=False), encoding="utf-8")
    return str(p)


@pytest.fixture
def matcher(templates_path):
    return IntentMatcher(templates_path=templates_path)


@pytest.fixture
def mock_bailian():
    cfg = BailianConfig(api_key="sk-test", workspace_id="ws-mock", knowledge_id="idx-mock-0000")
    return BailianClient(cfg)


@pytest.fixture
def task_queue():
    q = InMemoryTaskQueue()
    yield q
    # cleanup
    import asyncio
    try:
        asyncio.get_event_loop().run_until_complete(q.close())
    except Exception:
        pass


@pytest.fixture
def service(matcher, mock_bailian, task_queue):
    return RecommendationService(
        matcher=matcher,
        bailian=mock_bailian,
        task_queue=task_queue,
        queue_name="rag.queue",
    )


# ===== 测试 =====


@pytest.mark.asyncio
async def test_template_match_returns_sync_recommendation(service):
    """模板命中时同步返回 AssistantRecommendation（source=template）"""
    outcome = await service.recommend(
        session_id="s1", query="我车被追尾了", seq=1
    )
    assert outcome is not None
    assert outcome.source == "template"
    assert outcome.recommendation is not None
    assert outcome.recommendation.intent_id == "INT-CAR-001"
    assert outcome.rag_task_id is None
    assert outcome.recommendation.suggested_reply  # 有话术


@pytest.mark.asyncio
async def test_template_match_does_not_enqueue_rag(service):
    """模板命中不应往 rag 队列塞任务"""
    await service.recommend(session_id="s1", query="我车被追尾了", seq=1)
    # InMemory 队列不应有任务
    pending = await service._task_queue.get_pending_tasks("rag.queue")
    assert len(pending) == 0


@pytest.mark.asyncio
async def test_no_match_enqueues_rag_task(service):
    """模板没命中时丢 rag 队列，返回 outcome 含 rag_task_id"""
    outcome = await service.recommend(
        session_id="s2", query="今天天气真好", seq=1
    )
    assert outcome is not None
    assert outcome.source == "rag"  # 信号：这是异步路径
    assert outcome.recommendation is None  # 推荐是稍后异步到达
    assert outcome.rag_task_id is not None
    # 任务确实进了队列
    pending = await service._task_queue.get_pending_tasks("rag.queue")
    assert len(pending) == 1
    task = pending[0]
    assert task.payload["session_id"] == "s2"
    assert task.payload["query"] == "今天天气真好"
    assert task.payload["seq"] == 1
    assert task.session_id == "s2"


@pytest.mark.asyncio
async def test_recommend_passes_role_in_task(service):
    """role 参数应被传到 RAG 任务 payload"""
    outcome = await service.recommend(
        session_id="s3", query="随便问", seq=2, role="AGENT"
    )
    pending = await service._task_queue.get_pending_tasks("rag.queue")
    task = pending[0]
    assert task.payload["role"] == "AGENT"
