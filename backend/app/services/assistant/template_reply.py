"""
template_reply.py - 模板话术拼装器
对应 v2.1 §4.4.2 T1（模板话术 P95 ≤ 800ms）

输入：IntentMatcher.MatchResult
输出：AssistantRecommendation（统一推荐结构，给前端 + 给 DB 存）
"""

from __future__ import annotations
import logging
from dataclasses import dataclass, field
from typing import Any, Optional, List, Dict, Set, Tuple

from app.services.assistant.intent_matcher import MatchResult

logger = logging.getLogger(__name__)


@dataclass
class AssistantRecommendation:
    """统一的助手推荐结构（模板路径 / RAG 路径共用）"""
    intent_id: str
    intent_name: str
    category: str
    priority: str
    matched_keyword: str = ""
    suggested_reply: str = ""
    template_script: dict = field(default_factory=dict)
    knowledge_card: dict = field(default_factory=dict)
    source: str = "template"  # template / rag / fallback
    knowledge_refs: list = field(default_factory=list)  # RAG 召回的 chunk list
    latency_ms: int = 0


class TemplateReplyProvider:
    """从 MatchResult 拼装 AssistantRecommendation（同步、纯本地、~0ms）"""

    @staticmethod
    def build(result: MatchResult) -> AssistantRecommendation:
        parts = result.template_script or {}
        full = "".join(
            str(parts.get(k, "")) for k in ("opening", "main", "closing")
        ).strip()

        return AssistantRecommendation(
            intent_id=result.intent_id,
            intent_name=result.intent_name,
            category=result.category,
            priority=result.priority,
            matched_keyword=result.matched_keyword,
            suggested_reply=full,
            template_script=parts,
            knowledge_card=result.knowledge_card or {},
            source="template",
        )

    @staticmethod
    async def persist_template_log(
        db,
        session_id: str,
        query: str,
        seq: int,
        role: str,
        rec: AssistantRecommendation,
    ) -> None:
        """模板路径同步落 assistant_interaction_log（与 RagWorker._persist 对称）"""
        try:
            from app.models.assistant_interaction_log import AssistantInteractionLog
        except Exception:
            logger.warning("[TemplateReplyProvider] ORM 模型不可用，跳过落库")
            return
        log = AssistantInteractionLog(
            session_id=session_id,
            role=role,
            content=query,
            seq=seq,
            is_final=True,
            ai_intent=rec.intent_id,
            ai_recommended_knowledge=[],  # 模板路径不引用 RAG chunks
            ai_generated_reply=rec.suggested_reply,
            rag_task_id=None,
        )
        db.add(log)
        await db.commit()
