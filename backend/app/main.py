"""
main.py - FastAPI 入口
对应 v2.1 设计文档 §4 接口规范

【lifespan auto-bootstrap（v2.2 新增 · 产品化）】
启动时序：
[1] init_db()                              # 异步引擎初始化（PG 连通检查）
[2] get_task_queue()                       # InMemoryTaskQueue（默认）
[3] 读 .bailian_index.json                 # 如果存在 → 覆盖 settings.bailian_knowledge_id
    ├─ 存在 → 用其中的 knowledge_id       # 快速路径（30+ 秒 → 1 秒）
    └─ 不存在 → 调 KnowledgeBaseBootstrap.run() 把 knowledge/ 下所有文档建为新 index
        ├─ 成功 → 写 .bailian_index.json，settings.bailian_knowledge_id = new_id
        └─ 失败 → 降级 mock 模式，业务可手动 POST /api/v1/knowledge/bailian/sync 重试
[4] IntentMatcher / BailianClient / RecommendationService 初始化
[5] queue.register_handler(queue_rag, _rag_handler)  # RAG worker 启动

设计动机：客户拿到部署包 = 直接 `uvicorn` 起服务就行。
        客户不需要登录百炼控制台手动建库（10 套 / 50 套环境不可能让每个客户运维都操作）。
详见 design-v2-final.md §4.5 + docs/CHANGELOG.md v2.2。
"""
from __future__ import annotations
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from app.core.config import settings
from app.db.database import init_db, close_db, AsyncSessionLocal
from app.api.v1.sessions import router as sessions_router
from app.api.v1.knowledge import router as knowledge_router
from app.ws.routes import router as ws_router, set_recommender
from app.services.queue.factory import get_task_queue, close_task_queue

# 新增：助手链路依赖
from app.services.assistant.intent_matcher import IntentMatcher
from app.services.assistant.bailian_client import BailianClient, BailianConfig
from app.services.assistant.recommendation_service import RecommendationService
from app.services.assistant.rag_worker import RagWorker
from app.services.queue.task_queue import Task

# 日志
logging.basicConfig(
    level=getattr(logging, settings.app_log_level),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期"""
    # 启动
    # 挂载前端静态文件（坐席辅助 demo UI）
    try:
        static_dir = _os.path.join(
            _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))),
            "static"
        )
        app.mount("/static", StaticFiles(directory=static_dir), name="static")
        logger.info(f"\u2713 静态文件已挂载: {static_dir}")
    except Exception as e:
        logger.warning(f"静态文件挂载失败: {e}")

    logger.info("=" * 60)
    logger.info(f"坐席辅助系统启动 (env={settings.app_env}, port={settings.app_port})")
    logger.info("=" * 60)
    try:
        await init_db()
        logger.info("✓ 数据库初始化完成")
    except Exception as e:
        logger.warning(f"✗ 数据库初始化失败（如果是开发环境且无 PG，可忽略）: {e}")

    # 队列
    queue = None
    try:
        queue = await get_task_queue()
        logger.info(f"✓ TaskQueue 初始化: {type(queue).__name__}")
    except Exception as e:
        logger.warning(f"✗ TaskQueue 初始化失败: {e}")

    # 百炼 index 状态：启动时读 .bailian_index.json 覆盖 knowledge_id
    # 如果 .bailian_index.json 不存在 + BAILIAN_AUTO_BOOTSTRAP=true（默认），
    # 自动调 KnowledgeBaseBootstrap.run() 把 knowledge/ 下所有文档建为新 index（产品化）
    try:
        import json
        from pathlib import Path
        state_path = Path(settings.bailian_index_state_path)
        if state_path.exists():
            data = json.loads(state_path.read_text(encoding="utf-8"))
            kid = data.get("knowledge_id", "")
            if kid:
                settings.bailian_knowledge_id = kid
                logger.info(
                    f"✓ 百炼 index 状态已加载: knowledge_id={kid} mode={data.get('mode')}"
                )
        else:
            logger.info("· 未发现 .bailian_index.json")
            if settings.bailian_auto_bootstrap:
                try:
                    from app.services.knowledge.manager import KnowledgeBaseManager
                    from app.services.knowledge.bootstrap import (
                        KnowledgeBaseBootstrap,
                        BootstrapError,
                    )
                    mgr = KnowledgeBaseManager(knowledge_dir=settings.knowledge_dir)
                    docs = mgr.list_documents()
                    if docs:
                        bs = KnowledgeBaseBootstrap.from_settings()
                        result = await bs.run(docs=docs, mgr=mgr)
                        settings.bailian_knowledge_id = result.knowledge_id
                        logger.info(
                            f"✓ auto-bootstrap 完成: knowledge_id={result.knowledge_id} "
                            f"doc_count={result.doc_count} status={result.status}"
                        )
                    else:
                        logger.info("· knowledge/ 目录无文档，跳过 auto-bootstrap")
                except BootstrapError as e:
                    logger.warning(
                        f"✗ auto-bootstrap 业务异常（可手动 POST /api/v1/knowledge/bailian/sync 重试）: {e}"
                    )
                except Exception as e:
                    logger.warning(f"✗ auto-bootstrap 内部异常（降级 mock 模式运行）: {e}")
            else:
                logger.info("· BAILIAN_AUTO_BOOTSTRAP=false，跳过自动建库")
    except Exception as e:
        logger.warning(f"✗ 加载 bailian_index 状态失败（继续用默认值）: {e}")

    # 助手链路：模板 + 百炼客户端 + 推荐服务 + RAG worker
    try:
        matcher = IntentMatcher(templates_path=settings.intent_templates_path)
        bailian_cfg = BailianConfig(
            api_key=settings.dashscope_api_key,
            workspace_id=settings.bailian_workspace_id,
            knowledge_id=settings.bailian_knowledge_id,
            chat_model=settings.bailian_chat_model,
            request_timeout=settings.bailian_request_timeout,
            retrieve_cache_ttl=settings.bailian_retrieve_cache_ttl,
            retrieve_cache_size=settings.bailian_retrieve_cache_size,
        )
        bailian = BailianClient(
            bailian_cfg,
            mock_retrieve_delay=settings.mock_retrieve_delay,
            mock_generate_delay=settings.mock_generate_delay,
        )
        mode = "MOCK" if bailian_cfg.is_mock else "REAL"
        logger.info(f"✓ BailianClient mode={mode} workspace={bailian_cfg.workspace_id}")

        recommender = RecommendationService(
            matcher=matcher,
            bailian=bailian,
            task_queue=queue,  # type: ignore[arg-type]
            queue_name=settings.queue_rag,
        )
        set_recommender(app, recommender)
        logger.info("✓ RecommendationService 就绪")

        # 注册 RAG worker handler（消费 rag.queue 任务）
        if queue is not None:
            async def _rag_handler(task: Task) -> None:
                payload = task.payload or {}
                sid = payload.get("session_id") or task.session_id
                q = payload.get("query", "")
                seq = int(payload.get("seq", 0))
                role = payload.get("role", "CUSTOMER")

                # v6 改进：partial_callback 把 LLM 流式 token 推前端（打字机效果）
                #  - worker.run() 每 token 调一次 partial_callback
                #  - 推 ASSISTANT_RECOMMENDATION_PARTIAL 事件给 /ws/assistant
                #  - 流式异常时 worker 内部 fallback 阻塞 generate，partial_callback 不调
                from app.ws.routes import _broadcast_recommendation_partial

                async def _partial_cb(task_id: str, seq: int, token: str) -> None:
                    try:
                        await _broadcast_recommendation_partial(
                            session_id=sid,
                            task_id=task_id,
                            seq=seq,
                            delta=token,
                            is_final=False,
                        )
                    except Exception as bc_err:
                        # partial 推送失败不影响 worker（前端可能已经断 ws）
                        logger.debug(
                            f"[rag_worker] partial broadcast failed (ignored): {bc_err}"
                        )

                # 每个任务用独立 session 写库（避免长连接共享）
                async with AsyncSessionLocal() as db:
                    worker = RagWorker(
                        client=bailian,
                        session_id=sid,
                        db=db,
                        task_id=task.task_id,
                        partial_callback=_partial_cb,
                    )
                    rec = await worker.run(query=q, seq=seq, role=role,
                                           prefetched_chunks=payload.get("prefetched_chunks"))
                # 推 WS final 事件（在 with 块外，确保 DB session 关闭后再推）
                from app.ws.routes import _broadcast_recommendation
                await _broadcast_recommendation(sid, rec)
                # final 推送之后，再发一条 partial is_final=true 标记"打字结束"
                try:
                    await _broadcast_recommendation_partial(
                        session_id=sid,
                        task_id=task.task_id,
                        seq=seq,
                        delta="",
                        is_final=True,
                    )
                except Exception:
                    pass
                logger.info(f"[rag_worker] task {task.task_id} done")

            await queue.register_handler(settings.queue_rag, _rag_handler)
            logger.info(f"✓ RAG worker handler 已注册 → {settings.queue_rag}")
    except Exception as e:
        logger.exception(f"✗ 助手链路初始化失败: {e}")

    yield

    # 关闭
    logger.info("正在关闭...")
    await close_task_queue()
    await close_db()
    logger.info("✓ 关闭完成")


app = FastAPI(
    title="坐席辅助系统 API",
    description="智能坐席辅助系统 MVP - FastAPI 后端",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS（开发环境允许所有）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class UTF8JSONMiddleware(BaseHTTPMiddleware):
    """确保所有 JSON 响应都带 charset=utf-8（中文客户端兼容）"""

    async def dispatch(self, request, call_next):
        response: Response = await call_next(request)
        ct = response.headers.get("content-type", "")
        if ct.startswith("application/json") and "charset" not in ct:
            response.headers["content-type"] = "application/json; charset=utf-8"
        return response


app.add_middleware(UTF8JSONMiddleware)

# 路由
app.include_router(sessions_router)
app.include_router(knowledge_router)
app.include_router(ws_router)

# Demo 静态资源：暴露 audio_cache 给 demo 页播真实 wav
import os as _os
from fastapi.staticfiles import StaticFiles
_AUDIO_CACHE_DIR = _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))), "test-env", "audio_cache")
if _os.path.isdir(_AUDIO_CACHE_DIR):
    app.mount("/demo/audio-cache", StaticFiles(directory=_AUDIO_CACHE_DIR), name="demo-audio-cache")
