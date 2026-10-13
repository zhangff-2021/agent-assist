"""
bailian_client.py - 阿里云百炼客户端（RAG + LLM）
对应 v2.1 §4.4.3 RAG 接入 + §4.4.2 LLM 话术生成

设计要点：
- knowledge_id 含 "mock" 时走本地 mock（开发期 + 测试期不真发请求）
- 真模式：调底层 retrieve API（不依赖 app_id）+ dashscope 同步 SDK 调千问
- mock 模式：返回合成 chunk / echo 风格话术
- 切换无需调用方改代码，只改 settings 即可
"""

from __future__ import annotations
import loggingimport time
from dataclasses import dataclass, field
from typing import AsyncIterator, Optional, List, Dict, Set, Tuple

logger = logging.getLogger(__name__)


@dataclass
class BailianConfig:
    """百炼配置"""
    api_key: str
    workspace_id: str
    knowledge_id: str
    base_url: str = "https://{workspace_id}.cn-beijing.maas.aliyuncs.com"
    chat_model: str = "qwen-turbo"  # T2 兜底用；T1 模板不用
    request_timeout: float = 8.0  # 单次请求超时（秒）    retrieve_cache_ttl: float = 8.0    retrieve_cache_size: int = 256

    @property
    def is_mock(self) -> bool:
        """
        是否 mock 模式（判定优先级）：
        1. api_key 非空 → 真模式（用户已配置真 key，强制真用）
        2. knowledge_id 空 / 含 "mock" → mock 模式
        3. 否则真模式

        设计目的：让 .env 切真 DASHSCOPE_API_KEY 后，即使 .bailian_index.json
        还残留旧 mock id 也能立即走真链路，bootstrap 时再覆盖为真 id。
        """
        if self.api_key:
            return False
        if not self.knowledge_id:
            return True
        return "mock" in self.knowledge_id.lower()


@dataclass
class KnowledgeChunk:
    """知识库检索出的一个 chunk"""
    chunk_id: str
    doc_id: str = ""
    title: str = ""
    content: str = ""
    score: float = 0.0
    page_number: Optional[int] = None


@dataclass
class GenerationResult:
    """LLM 生成结果"""
    text: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    finish_reason: str = "stop"


# ===== 系统 Prompt（T2 用） =====

_DEFAULT_SYSTEM_PROMPT = """你是保险公司的智能坐席助手。
- 根据【知识库内容】和【客户最新问题】，生成一段 100-160 字的话术
- 语气专业、共情、简洁；不要堆砌官话
- 引用知识库内容时用"根据我们公司规定..."开头
- 如果知识库内容不足以回答，直接说明并建议转接人工
- 输出纯文本，不要 Markdown 标题或列表标记- 内容应包含直接回答、办理条件或所需材料、关键步骤/时效，以及必要的注意事项- 知识库没有明确依据的内容不要自行编造"""


class BailianClient:
    """百炼客户端（mock + 真模式自动切换）"""

    def __init__(
        self,
        config: BailianConfig,
        mock_retrieve_delay: float = 0.0,
        mock_generate_delay: float = 0.0,
    ):
        self._cfg = config
        # mock 模式下注入的模拟延迟（秒），用于离线测算 RAG 链路时延
        self._mock_retrieve_delay = mock_retrieve_delay
        self._mock_generate_delay = mock_generate_delay        self._retrieve_cache: Dict[Tuple[str, str, int], Tuple[float, List[KnowledgeChunk]]] = {}
        if not config.is_mock and not config.api_key:
            raise ValueError("api_key is required in real mode")

    # ===== 检索 =====

    async def retrieve(self, query: str, top_k: int = 5) -> List[KnowledgeChunk]:
        """
        从知识库检索相关 chunks
        - mock 模式：返回 1-3 个合成 chunk
        - 真模式：调百炼底层 retrieve API
        """
        if not query or not query.strip():
            return []

        cache_ttl = max(0.0, self._cfg.retrieve_cache_ttl)        cache_key = (self._cfg.knowledge_id, query.strip(), top_k)        if cache_ttl > 0:            cached = self._retrieve_cache.get(cache_key)            if cached is not None:                cached_at, chunks = cached                if time.monotonic() - cached_at < cache_ttl:                    logger.info("[BailianClient] retrieve cache hit query='%s...' chunks=%s", query[:30], len(chunks))                    return list(chunks)                self._retrieve_cache.pop(cache_key, None)        if self._cfg.is_mock:            chunks = await self._mock_retrieve(query, top_k)        else:            chunks = await self._real_retrieve(query, top_k)        if cache_ttl > 0:            if len(self._retrieve_cache) >= max(1, self._cfg.retrieve_cache_size):                oldest_key = min(self._retrieve_cache, key=lambda k: self._retrieve_cache[k][0])                self._retrieve_cache.pop(oldest_key, None)            self._retrieve_cache[cache_key] = (time.monotonic(), list(chunks))        return chunks

    async def _mock_retrieve(self, query: str, top_k: int) -> List[KnowledgeChunk]:
        """mock 模式：用 query 关键词合成 1-3 个 chunk（可注入延迟模拟真实网络）"""
        if self._mock_retrieve_delay > 0:
            import asyncio
            await asyncio.sleep(self._mock_retrieve_delay)
        # 简单按 query 长度决定返回数量（1-3）
        n = min(3, max(1, len(query) // 12 + 1))
        # 选前 2 个关键词当 title hint
        words = [w for w in query if len(w) > 1][:3]
        hint = "、".join(words) if words else "通用"
        chunks = []
        for i in range(n):
            chunks.append(
                KnowledgeChunk(
                    chunk_id=f"mock-chunk-{i}",
                    doc_id=f"mock-doc-{i}",
                    title=f"[MOCK] {hint}相关文档 #{i+1}",
                    content=f"[MOCK 知识] 关于「{query}」的第 {i+1} 条参考资料：请联系坐席参考知识库第 {i+1} 条。",
                    score=0.85 - i * 0.05,
                )
            )
        logger.info(f"[BailianClient.mock] retrieve query='{query[:30]}...' chunks={n}")
        return chunks

    async def _real_retrieve(self, query: str, top_k: int) -> List[KnowledgeChunk]:
        """真模式：HTTP 调百炼底层 RAG retrieve API"""
        import asyncio
        from app.services.assistant.bailian_http import retrieve_index
        try:
            data = await asyncio.get_event_loop().run_in_executor(None, 
                retrieve_index,
                self._cfg.api_key,
                self._cfg.workspace_id,
                self._cfg.knowledge_id,
                query,
                top_k,
            )
        except Exception as e:
            logger.exception(f"[BailianClient.real] retrieve failed: {e}")
            return []
        nodes = data.get("nodes", []) if isinstance(data, dict) else []
        out: List[KnowledgeChunk] = []
        for n in nodes:
            meta = n.get("metadata", {}) or {}
            out.append(
                KnowledgeChunk(
                    chunk_id=str(n.get("id") or meta.get("_id", "")),
                    doc_id=str(meta.get("doc_id", "")),
                    title=str(meta.get("doc_name", "") or meta.get("title", "")),
                    content=str(n.get("text", "")),
                    score=float(n.get("score", 0.0) or 0.0),
                )
            )
        logger.info(
            f"[BailianClient.real] retrieve query='{query[:30]}...' chunks={len(out)}"
        )
        return out

    # ===== 生成 =====

    async def generate(
        self,
        prompt: str,
        system: str = _DEFAULT_SYSTEM_PROMPT,
    ) -> GenerationResult:
        """
        调千问生成话术（非流式）
        - mock 模式：返回 echo 风格话术（可注入延迟模拟真实 LLM 推理）
        - 真模式：调 dashscope Generation.call
        """
        if self._cfg.is_mock:
            if self._mock_generate_delay > 0:
                import asyncio
                await asyncio.sleep(self._mock_generate_delay)
            return self._mock_generate(prompt)

        return await self._real_generate(prompt, system)

    async def generate_stream(
        self,
        prompt: str,
        system: str = _DEFAULT_SYSTEM_PROMPT,
    ) -> AsyncIterator[str]:
        """
        流式生成
        - mock 模式：把 mock 文本按字切分 yield（10ms/字 模拟流式效果）
        - 真模式：调 dashscope 流式接口（dashscope SDK 是同步 IO，通过 queue + producer
                 线程把同步 generator 桥接成 async generator，避免阻塞 event loop）
        """
        if self._cfg.is_mock:
            if self._mock_generate_delay > 0:
                import asyncio as _aio
                await _aio.sleep(self._mock_generate_delay)
            text = self._mock_generate(prompt).text
            for ch in text:
                yield ch
                # 10ms/字 模拟流式
                import asyncio as _aio
                await _aio.sleep(0.01)
            return

        async for token in self._real_generate_stream(prompt, system):
            yield token

    def _mock_generate(self, prompt: str) -> GenerationResult:
        """mock 模式：把 prompt 中的"客户问"内容提一下，凑一段兜底话术"""
        if self._mock_generate_delay > 0:
            import asyncio
            # 同步入口不能用 await，调用方在异步层 sleep 后再调 _mock_generate
            # 这里我们改成：调用方（async）先 await sleep，再调 _mock_generate
            pass
        # 抓出 prompt 里 "客户问：xxxx" 后面那一段当 hint
        hint = ""
        if "客户问" in prompt:
            seg = prompt.split("客户问", 1)[1]
            hint = seg.split("\n", 1)[0].strip("：: \n")[:30]
        text = (
            f"（MOCK 兜底）关于您提到的「{hint or '咨询'}」，我们已记录，"
            f"请坐席参考知识库后回复；如需紧急处理可先转接人工。"
        )
        return GenerationResult(text=text, model="mock-qwen", input_tokens=0, output_tokens=len(text))

    async def _real_generate(self, prompt: str, system: str) -> GenerationResult:
        """真模式：调 dashscope SDK 同步生成"""
        import asyncio
        try:
            from dashscope import Generation
        except ImportError:
            logger.warning("[BailianClient] dashscope SDK 未安装；返回 stub")
            return GenerationResult(text="[TODO: dashscope not installed]", model=self._cfg.chat_model)

        def _call() -> GenerationResult:
            resp = Generation.call(
                model=self._cfg.chat_model,
                prompt=prompt,
                system_prompt=system,
                api_key=self._cfg.api_key,
                # 60 会截断稍长的推荐话术（例如服务范围列表）。                max_tokens=120,
            )
            if getattr(resp, "status_code", 200) != 200:
                raise RuntimeError(
                    f"dashscope generate failed: code={getattr(resp, 'status_code', '?')} "
                    f"msg={getattr(resp, 'message', '')}"
                )
            text = (resp.output.get("text", "") if resp.output else "")
            usage = getattr(resp, "usage", None) or {}
            return GenerationResult(
                text=text,
                model=self._cfg.chat_model,
                input_tokens=int(usage.get("input_tokens", 0) or 0),
                output_tokens=int(usage.get("output_tokens", 0) or 0),
            )

        try:
            return await asyncio.get_event_loop().run_in_executor(None, _call)
        except Exception as e:
            logger.exception(f"[BailianClient.real] generate failed: {e}")
            return GenerationResult(text=f"[generate error: {e}]", model=self._cfg.chat_model)

    async def _real_generate_stream(
        self, prompt: str, system: str
    ) -> AsyncIterator[str]:
        """
        真模式：流式生成（dashscope Generation.call stream=True + incremental_output=True）

        关键设计：dashscope SDK 的 stream=True 是同步阻塞 IO（requests.post + iter_lines），
        不能直接在 async 函数里 for 迭代（会阻塞 event loop）。所以用：
        - 后台 executor 线程跑同步 generator
        - 把每 token 塞到 asyncio.Queue（put_nowait 线程安全）
        - async 端 await queue.get() 然后 yield
        - 流结束 producer put 哨兵对象通知 async 端退出
        """
        import asyncio
        try:
            from dashscope import Generation
        except ImportError:
            logger.warning("[BailianClient.stream] dashscope SDK 未安装；返回空流")
            return

        queue: asyncio.Queue = asyncio.Queue()
        _DONE = object()  # 哨兵对象（不能用 str，避免和 token 撞）

        def _producer() -> None:
            """后台线程：跑 dashscope 同步 stream，把每 token 塞 queue"""
            try:
                responses = Generation.call(
                    model=self._cfg.chat_model,
                    prompt=prompt,
                    system_prompt=system,
                    api_key=self._cfg.api_key,
                    # 与非流式生成保持一致，避免流式结果在中途被截断。                    max_tokens=120,
                    stream=True,           # 关键：开启流式
                    incremental_output=True,  # 增量（每个 chunk 仅含新内容，不重复）
                )
                for resp in responses:
                    # 状态检查
                    if getattr(resp, "status_code", 200) != 200:
                        logger.warning(
                            f"[BailianClient.stream] non-OK: "
                            f"code={getattr(resp, 'status_code', '?')} "
                            f"msg={getattr(resp, 'message', '')}"
                        )
                        break
                    # 提取 token
                    chunk_text = ""
                    try:
                        chunk_text = (resp.output.get("text", "") if resp.output else "")
                    except (AttributeError, KeyError):
                        pass
                    if chunk_text:
                        try:
                            queue.put_nowait(chunk_text)
                        except Exception:
                            # queue 已满或被关闭（极端情况）
                            break
                    # 判结束
                    try:
                        fr = (resp.output.get("finish_reason") if resp.output else None)
                        if fr and fr != "null":
                            break
                    except (AttributeError, KeyError):
                        pass
            except Exception as e:
                logger.exception(f"[BailianClient.stream] producer error: {e}")
            finally:
                try:
                    queue.put_nowait(_DONE)
                except Exception:
                    pass

        loop = asyncio.get_event_loop()
        # 用默认 executor 跑 producer（不 await，让它后台跑）
        loop.run_in_executor(None, _producer)

        while True:
            item = await queue.get()
            if item is _DONE:
                return
            yield item

    # ===== 知识库管理（建/删 index）=====

    async def create_knowledge_base(
        self,
        name: str,
        doc_paths: Optional[list] = None,
    ) -> str:
        """
        创建百炼知识库 index，并把本地文档上传进去
        - mock 模式：返回 "idx-mock-{uuid4}"，不真上传（用于 dev/test 阶段）
        - 真模式：调百炼 create index HTTP + 上传文档（联调时实现）
        返回：knowledge_id（可立即用于 retrieve）
        """
        if self._cfg.is_mock:
            return await self._mock_create_kb(name, doc_paths or [])

        return await self._real_create_kb(name, doc_paths or [])

    async def _mock_create_kb(self, name: str, doc_paths: list) -> str:
        """mock 模式：返回 fake knowledge_id（不真上传）"""
        import asyncio
        import uuid
        # 模拟网络延迟
        await asyncio.sleep(0.05)
        kid = f"idx-mock-{uuid.uuid4().hex[:12]}"
        logger.info(
            f"[BailianClient.mock] create_kb name='{name}' "
            f"doc_count={len(doc_paths)} → knowledge_id={kid}"
        )
        return kid

    async def _real_create_kb(self, name: str, doc_paths: list) -> str:
        """
        真模式：调百炼 RAG Index API 建库并导入文档
        流程（新版 maas.aliyuncs.com）：
          1) 对每个文件：applyFileUploadLease → 上传到 OSS → addFile（拿到 file_id）
          2) 一次性：create_v2（传 file_ids + embedding model）→ 拿 pipelineId + ingestionId
          3) 轮询 index_job/status 直到 ingestion_status=COMPLETED
        返回：pipelineId（即可用于 retrieve 的 index_id）
        """
        if not doc_paths:
            raise ValueError("doc_paths 不能为空")
        if not self._cfg.workspace_id or self._cfg.workspace_id.startswith("ws-mock"):
            raise ValueError(
                f"workspace_id 无效：{self._cfg.workspace_id}（真模式必须配置真 workspace）"
            )

        import asyncio
        from app.services.assistant.bailian_http import (
            apply_file_upload_lease,
            upload_to_signed_url,
            add_file,
            create_index_v2,
            poll_index_job_status,
        )

        # 1) 串行上传所有文件（避免触发限流；如需并发可改 gather）
        file_ids: List[str] = []
        for p in doc_paths:
            logger.info(f"[BailianClient.real] uploading {p}")
            lease = await asyncio.get_event_loop().run_in_executor(None, 
                apply_file_upload_lease, self._cfg.api_key, self._cfg.workspace_id, p
            )
            await asyncio.get_event_loop().run_in_executor(None, upload_to_signed_url, lease["param"], p)
            file_id = await asyncio.get_event_loop().run_in_executor(None, 
                add_file,
                self._cfg.api_key,
                self._cfg.workspace_id,
                lease["lease_id"],
            )
            file_ids.append(file_id)
            logger.info(f"[BailianClient.real] uploaded → file_id={file_id}")

        # 2) 一次性创建 index + 导入
        logger.info(
            f"[BailianClient.real] create_index name='{name}' doc_count={len(file_ids)}"
        )
        index_id, job_id = await asyncio.get_event_loop().run_in_executor(None, 
            create_index_v2,
            self._cfg.api_key,
            self._cfg.workspace_id,
            name,
            file_ids,
        )

        # 3) 轮询直到完成（30s × 60 = 30 分钟超时）
        final_status = await asyncio.get_event_loop().run_in_executor(None, 
            poll_index_job_status,
            self._cfg.api_key,
            self._cfg.workspace_id,
            index_id,
            job_id,
            max_wait_s=1800,
            interval_s=3,
        )
        logger.info(
            f"[BailianClient.real] create_kb done: index_id={index_id} status={final_status}"
        )
        return index_id

    async def delete_knowledge_base(self, knowledge_id: str) -> None:
        """
        删除百炼知识库 index
        - mock 模式：no-op（不真删）
        - 真模式：调百炼 delete HTTP
        """
        if not knowledge_id:
            return
        if self._cfg.is_mock:
            logger.info(f"[BailianClient.mock] delete_kb id={knowledge_id} (no-op)")
            return
        await self._real_delete_kb(knowledge_id)

    async def _real_delete_kb(self, knowledge_id: str) -> None:
        """真模式：调百炼 delete index HTTP"""
        import asyncio
        from app.services.assistant.bailian_http import delete_index
        await asyncio.get_event_loop().run_in_executor(None, 
            delete_index, self._cfg.api_key, self._cfg.workspace_id, knowledge_id
        )
        logger.info(f"[BailianClient.real] delete_kb id={knowledge_id} done")
