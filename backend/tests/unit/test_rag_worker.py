"""
test_rag_worker.py - RAG Worker 单测（mock 客户端 + mock DB session）
"""
from __future__ import annotations
import pytest
from dataclasses import dataclass
from typing import Optional, List, Dict, Set, Tuple

from app.services.assistant.rag_worker import RagWorker
from app.services.assistant.bailian_client import (
    BailianClient,
    BailianConfig,
    KnowledgeChunk,
    GenerationResult,
)
from app.services.assistant.template_reply import AssistantRecommendation
from app.services.queue.task_queue import Task


# ===== 假 DB session（避免真 SQLAlchemy）=====

class FakeInteractionLog:
    def __init__(self, **kwargs):
        self.id = 1
        for k, v in kwargs.items():
            setattr(self, k, v)


class FakeDbSession:
    """只记录 add/commit，return 一个伪对象让 worker 写字段"""
    def __init__(self):
        self.added = []
        self.committed = False

    def add(self, obj):
        self.added.append(obj)

    async def commit(self):
        self.committed = True

    async def refresh(self, obj):
        pass


# ===== 测试用 mock client =====

@dataclass
class FakeClient(BailianClient):
    """mock 模式的 BailianClient，但用固定 chunks + 固定 reply 方便断言"""
    fixed_chunks: list = None
    fixed_reply: str = "（MOCK 测试）请坐席参考知识库后回复。"
    fixed_model: str = "mock-test-qwen"

    def __init__(self, chunks=None, reply: str = None):
        # 跳过父类校验
        cfg = BailianConfig(api_key="sk-test", workspace_id="ws-mock", knowledge_id="idx-mock-0000")
        self._cfg = cfg
        self.fixed_chunks = chunks or [
            KnowledgeChunk(
                chunk_id="c1", doc_id="d1", title="[MOCK] 文档1",
                content="[MOCK] 关于客户问题第 1 条参考资料。", score=0.9,
            ),
            KnowledgeChunk(
                chunk_id="c2", doc_id="d2", title="[MOCK] 文档2",
                content="[MOCK] 关于客户问题第 2 条参考资料。", score=0.8,
            ),
        ]
        if reply is not None:
            self.fixed_reply = reply
        self.fixed_model = "mock-test-qwen"

    async def retrieve(self, query, top_k=5):
        return self.fixed_chunks

    async def generate(self, prompt, system=""):
        return GenerationResult(text=self.fixed_reply, model=self.fixed_model)

    async def generate_stream(self, prompt, system=""):
        for ch in self.fixed_reply:
            yield ch


# ===== 测试 =====


@pytest.mark.asyncio
async def test_worker_runs_and_returns_recommendation():
    """worker 跑通：retrieve + generate + 返回 AssistantRecommendation"""
    client = FakeClient()
    worker = RagWorker(client=client, session_id="test_session_001")

    rec = await worker.run(query="我的车被追尾了怎么办？", seq=1)
    assert rec is not None
    assert rec.source == "rag"
    assert rec.suggested_reply == "（MOCK 测试）请坐席参考知识库后回复。"
    assert rec.intent_id == "INT-RAG-FALLBACK"  # 没匹配模板时 RAG 兜底
    assert len(rec.knowledge_refs) == 2
    # knowledge_refs 是 List[dict]（JSONB 友好）
    assert rec.knowledge_refs[0]["chunk_id"] == "c1"


@pytest.mark.asyncio
async def test_worker_persists_interaction_log():
    """worker 完成后应写入 interaction_log"""
    client = FakeClient()
    db = FakeDbSession()
    worker = RagWorker(client=client, session_id="test_session_002", db=db)

    rec = await worker.run(query="车险理赔要带啥材料？", seq=5)
    assert db.committed is True
    assert len(db.added) == 1
    log = db.added[0]
    assert log.session_id == "test_session_002"
    assert log.seq == 5
    assert log.role == "CUSTOMER"  # 默认转写来源
    assert log.ai_generated_reply == "（MOCK 测试）请坐席参考知识库后回复。"
    # knowledge refs 应被序列化成 JSONB 兼容 List[dict]
    assert isinstance(log.ai_recommended_knowledge, list)
    assert log.ai_recommended_knowledge[0]["chunk_id"] == "c1"


@pytest.mark.asyncio
async def test_worker_passes_rag_task_id_in_log():
    """worker 接收 task_id 时应写入 rag_task_id（关联 task_record）"""
    client = FakeClient()
    db = FakeDbSession()
    worker = RagWorker(
        client=client, session_id="test_session_003", db=db, task_id="rag_task_xyz"
    )
    await worker.run(query="保单贷款怎么办", seq=1)
    log = db.added[0]
    assert log.rag_task_id == "rag_task_xyz"


@pytest.mark.asyncio
async def test_worker_degrades_on_retrieve_failure():
    """retrieve 抛异常时降级：generate 仍能跑（用空 hits）"""
    class BrokenRetrieveClient(FakeClient):
        async def retrieve(self, query, top_k=5):
            raise RuntimeError("retrieval failed")

    client = BrokenRetrieveClient()
    db = FakeDbSession()
    worker = RagWorker(client=client, session_id="test_session_004", db=db)

    rec = await worker.run(query="车险出险", seq=1)
    assert rec is not None
    # 降级时 knowledge_refs 是空
    assert rec.knowledge_refs == []
    # 但 generate 兜底话术还在
    assert rec.suggested_reply
