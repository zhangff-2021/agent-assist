"""
recommendation_service.py - 推荐服务编排
对应 v2.1 §4.4 端到端流水线

入口（被 WS 调）：

    recommend(session_id, query, seq, role)
        ├─ IntentMatcher.match(query) 命中？
        │   ├─ 命中：TemplateReplyProvider.build() → 同步返回（source=template）
        │   └─ 未命中：丢 rag.queue → 返回 outcome(source=rag, rag_task_id=...)
        └─ 调用方根据 outcome.source 决定：
              source=template → 立刻推 WS
              source=rag      → RAG worker 完成后由 ws_broadcaster 推 WS
"""

from __future__ import annotations
import logging
import asyncio
import time
from dataclasses import dataclass, asdict
from typing import Optional, List, Dict, Set, Tuple

from app.services.assistant.intent_matcher import IntentMatcher
from app.services.assistant.template_reply import TemplateReplyProvider, AssistantRecommendation
from app.services.assistant.bailian_client import BailianClient
from app.services.queue.task_queue import TaskQueue, Task

logger = logging.getLogger(__name__)


@dataclass
class RecommendationOutcome:
    """recommend() 的返回值"""
    source: str  # "template" / "rag"
    recommendation: Optional[AssistantRecommendation] = None  # template 同步 / rag 异步时 None
    rag_task_id: Optional[str] = None


class RecommendationService:
    """编排：先模板，没命中丢 RAG 队列"""

    def __init__(
        self,
        matcher: IntentMatcher,
        bailian: BailianClient,
        task_queue: TaskQueue,
        queue_name: str = "rag.queue",
    ):
        self._matcher = matcher
        self._bailian = bailian
        self._task_queue = task_queue
        self._queue_name = queue_name
        self._prefetches = {}

    def discard_prefetch(self, session_id: str, role: str = "CUSTOMER") -> None:
        entry = self._prefetches.pop((session_id, role.upper()), None)
        if entry is not None:
            entry[2].cancel()

    def prefetch(self, session_id: str, query: str, role: str = "CUSTOMER") -> None:
        if role.upper() != "CUSTOMER" or not query.strip():
            return
        key = (session_id, role.upper())
        now = time.monotonic()
        for old_key, entry in list(self._prefetches.items()):
            if now - entry[1] > 8:
                self.discard_prefetch(*old_key)
        previous = self._prefetches.get(key)
        if previous is not None and (previous[0] == query.strip() or now - previous[1] < 1.5):
            return
        self.discard_prefetch(session_id, role)
        if self._matcher.match(query) is not None or len(self._prefetches) >= 256:
            return

        async def retrieve():
            try:
                return await asyncio.wait_for(self._bailian.retrieve(query, top_k=2), timeout=8)
            except Exception:
                logger.warning("[RecSvc] prefetch failed", exc_info=True)
                return None

        self._prefetches[key] = (query.strip(), now, asyncio.create_task(retrieve()))
        logger.info("[RecSvc] retrieval prefetch session=%s", session_id)

    async def recommend(
        self,
        session_id: str,
        query: str,
        seq: int,
        role: str = "CUSTOMER",
        tenant_id: str = "",
        seat_number: str = "",
        call_id: str = "",
    ) -> RecommendationOutcome:
        """
        同步决策：返回 template 即出 / 异步 RAG 任务 id
        """
        match = self._matcher.match(query)
        entry = self._prefetches.pop((session_id, role.upper()), None)
        if match is not None:
            if entry is not None:
                entry[2].cancel()
            rec = TemplateReplyProvider.build(match)
            logger.info(
                f"[RecSvc] template hit session={session_id} seq={seq} intent={rec.intent_id}"
            )
            return RecommendationOutcome(source="template", recommendation=rec)

        # 未命中：丢 RAG 队列
        payload = {
            "session_id": session_id,
            "query": query,
            "seq": seq,
            "role": role,
            "tenant_id": tenant_id,
            "seatNumber": seat_number,
            "call_id": call_id,
        }
        if entry is not None:
            if entry[0] == query.strip() and time.monotonic() - entry[1] <= 8:
                started = time.monotonic()
                chunks = await entry[2]
                if chunks:
                    payload["prefetched_chunks"] = [asdict(chunk) for chunk in chunks]
                logger.info("[RecSvc] prefetch reuse session=%s wait_ms=%d success=%s",
                            session_id, int((time.monotonic() - started) * 1000), bool(chunks))
            else:
                entry[2].cancel()
                logger.info("[RecSvc] prefetch discarded: revised or expired session=%s", session_id)
        task = Task(queue=self._queue_name, session_id=session_id, payload=payload)
        task_id = await self._task_queue.enqueue(task)
        logger.info(
            f"[RecSvc] rag enqueued session={session_id} seq={seq} task_id={task_id}"
        )
        return RecommendationOutcome(source="rag", rag_task_id=task_id)
