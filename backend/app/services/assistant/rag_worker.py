"""
rag_worker.py - RAG 推荐 worker
对应 v2.1 §4.4.3 rag.queue

流程（每个任务）：
1. 调 BailianClient.retrieve(query, top_k=5) 拿相关 chunk
2. 把 chunks 拼到 prompt，调 BailianClient.generate_stream(prompt) 流式拿话术
   - 每个 token 通过 partial_callback 推给前端（打字机效果）
   - 流式异常 → fallback 到阻塞 generate()，保证 30 端到端测试不破
3. 构造 AssistantRecommendation(source="rag", knowledge_refs=chunks)
4. 落 assistant_interaction_log（含 rag_task_id 关联 task_record）—— 只在 final 落
5. 由调用方负责推 WS 给前端

输入：Task(payload={session_id, query, seq, role, ...})
输出：AssistantRecommendation（给 RecommendationService 推 WS）
"""

from __future__ import annotations

import logging

import time

from typing import Awaitable, Callable, Optional, List, Dict, Set, Tuple

from app.services.assistant.bailian_client import BailianClient, KnowledgeChunk
from app.services.assistant.template_reply import AssistantRecommendation

logger = logging.getLogger(__name__)


_RAG_FALLBACK_INTENT_ID = "INT-RAG-FALLBACK"
_RAG_FALLBACK_INTENT_NAME = "RAG 兜底生成"


# partial_callback 签名：async def cb(task_id: str, seq: int, token: str) -> None
PartialCallback = Callable[[str, int, str], Awaitable[None]]


class RagWorker:
    """单任务执行器（每次 run 处理一条任务）"""

    def __init__(
        self,
        client: BailianClient,
        session_id: str,
        db: Optional[object] = None,
        task_id: Optional[str] = None,
        partial_callback: Optional[PartialCallback] = None,
    ):
        self._client = client
        self._session_id = session_id
        self._db = db
        self._task_id = task_id
        # 可选：partial token 回调（流式 generate 时每 token 触发一次）
        self._partial_callback = partial_callback

    async def run(self, query: str, seq: int, role: str = "CUSTOMER", prefetched_chunks: Optional[list] = None) -> AssistantRecommendation:
        """
        执行一次 RAG 推荐
        :param query: 客户最新转写文本
        :param seq: 该会话内的句序号
        :param role: 转写来源（CUSTOMER / AGENT / SYSTEM）

        行为：
        - 调 generate_stream 流式拿话术；每 token 通过 partial_callback 推前端
        - 流式异常 → fallback 阻塞 generate()（保证 30 端到端测试通过率）
        - 最终只返回一条 AssistantRecommendation（含完整 suggested_reply）给落库 + final 推送
        """
        t0 = time.time()
        chunks: List[KnowledgeChunk] = []

        # ===== Stage 1: retrieve =====
        t_r_start = time.time()
        try:
            if prefetched_chunks is not None:
                chunks = [KnowledgeChunk(**chunk) for chunk in prefetched_chunks]
            else:
                chunks = await self._client.retrieve(query, top_k=2)
        except Exception as e:
            logger.warning(f"[RagWorker] retrieve failed, degrade: {e}", exc_info=True)
        t_retrieve_ms = int((time.time() - t_r_start) * 1000)

        # ===== Stage 2: build prompt =====
        t_b_start = time.time()
        prompt = self._build_prompt(query, chunks)
        t_build_ms = int((time.time() - t_b_start) * 1000)

        reply_text = ""
        # 流式路径下，model_name 落到 knowledge_card 时取 client 配置（_cfg 是私有但稳定）
        model_name = getattr(self._client, "_cfg", None)
        model_name = model_name.chat_model if model_name else "unknown"
        stream_used = False

        # ===== Stage 3: LLM generate =====
        t_gen_start = time.time()
        t_gen_ms = 0

        # 优先尝试流式
        if self._partial_callback is not None:
            try:
                tokens: List[str] = []
                async for token in self._client.generate_stream(prompt):
                    tokens.append(token)
                    t_gen_ms = int((time.time() - t_gen_start) * 1000)
                    # 每 token 推前端（partial_callback 内部 try/except 隔离错误）
                    try:
                        await self._partial_callback(
                            self._task_id or "", seq, token
                        )
                    except Exception as cb_err:
                        logger.warning(
                            f"[RagWorker] partial_callback failed (ignored): {cb_err}"
                        )
                reply_text = "".join(tokens)
                stream_used = True
                t_gen_ms = int((time.time() - t_gen_start) * 1000)
                logger.info(
                    f"[RagWorker] streamed {len(tokens)} tokens, "
                    f"total {len(reply_text)} chars, gen_ms={t_gen_ms}"
                )
            except Exception as e:
                logger.warning(
                    f"[RagWorker] generate_stream failed, fallback to blocking: {e}",
                    exc_info=True,
                )
                # 失败时 reply_text 可能是部分内容，丢弃重试阻塞
                reply_text = ""
                stream_used = False

        # fallback：阻塞 generate（也用于 partial_callback=None 的旧调用方）
        if not stream_used:
            t_gen_start = time.time()
            try:
                gen = await self._client.generate(prompt)
                reply_text = gen.text
                model_name = gen.model
            except Exception as e:
                logger.warning(
                    f"[RagWorker] generate failed, fallback text: {e}", exc_info=True
                )
                reply_text = "（兜底）知识库和 LLM 都不可用，请坐席参考标准 SOP 后回复。"
                model_name = "fallback"
            t_gen_ms = int((time.time() - t_gen_start) * 1000)

        latency_ms = int((time.time() - t0) * 1000)
        rec = AssistantRecommendation(
            intent_id=_RAG_FALLBACK_INTENT_ID,
            intent_name=_RAG_FALLBACK_INTENT_NAME,
            category="rag_fallback",
            priority="P1",
            matched_keyword="",
            suggested_reply=reply_text,
            template_script={},
            knowledge_card={
                "title": "RAG 兜底生成（无模板命中）",
                "key_points": [c.title for c in chunks if c.title][:5] or ["无相关知识库命中"],
                # stage timing
                "stage_retrieve_ms": t_retrieve_ms,
                "stage_build_ms": t_build_ms,
                "stage_generate_ms": t_gen_ms,
            },
            source="rag",
            knowledge_refs=[
                {
                    "chunk_id": c.chunk_id,
                    "doc_id": c.doc_id,
                    "title": c.title,
                    "content": c.content,
                    "score": c.score,
                }
                for c in chunks
            ],
            latency_ms=latency_ms,
        )
        # 模型名记到 knowledge_card 里方便调试
        rec.knowledge_card["model"] = model_name
        rec.knowledge_card["latency_ms"] = latency_ms
        rec.knowledge_card["streamed"] = stream_used  # 标记是否走了流式

        # 3) 落库
        if self._db is not None:
            await self._persist(db=self._db, query=query, seq=seq, role=role, rec=rec)

        logger.info(
            f"[RagWorker] session={self._session_id} seq={seq} "
            f"chunks={len(chunks)} "
            f"retrieve={t_retrieve_ms}ms build={t_build_ms}ms gen={t_gen_ms}ms "
            f"total={latency_ms}ms stream={stream_used}"
        )
        return rec

    def _build_prompt(self, query: str, chunks: List[KnowledgeChunk]) -> str:
        """拼 prompt：知识库 hits + 客户问题"""
        if chunks:
            kb_text = "\n\n".join(
                f"【{i+1}】{c.title}\n{c.content[:700]}" for i, c in enumerate(chunks)
            )
        else:
            kb_text = "（知识库无相关命中）"
        return (
            f"【客户最新问题】\n{query}\n\n"
            f"【知识库内容】\n{kb_text}\n\n"
            "请根据以上内容生成一段客服可直接对客户说的精简推荐话术。\n"
            "\n"
            "要求：\n"
            "1. 总长度控制在100-160个中文字符；\n"
            "2. 必须先直接回答客户问题，再补充办理条件、关键步骤、时效或注意事项；\n"
            "3. 最多保留5个最重要要点，信息不足时只输出知识库明确支持的内容；\n"
            "4. 只输出完整话术；\n"
            "5. 不输出分析过程、标题、Markdown、知识库原文或重复说明；\n"
            "6. 必须完整结束，不得在句子或列表中间截断。"
        )

    async def _persist(self, db, query: str, seq: int, role: str, rec: AssistantRecommendation) -> None:
        """落 assistant_interaction_log"""
        # 用 ORM 模型，但用 db.add 而不是 db.add(db.models.AssistantInteractionLog(...))
        # 因为 ORM 模型类型我们这里不强引用，方便测试用 FakeDbSession
        try:
            from app.models.assistant_interaction_log import AssistantInteractionLog
        except Exception:
            logger.warning("[RagWorker] ORM 模型不可用，跳过落库")
            return
        log = AssistantInteractionLog(
            session_id=self._session_id,
            role=role,
            content=query,
            seq=seq,
            is_final=True,
            ai_intent=rec.intent_id,
            ai_recommended_knowledge=rec.knowledge_refs,
            ai_generated_reply=rec.suggested_reply,
            rag_task_id=self._task_id,
        )
        db.add(log)
        await db.commit()
