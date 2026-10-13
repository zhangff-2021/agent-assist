"""
knowledge.py - 知识库管理 REST API
对应 v2.1 §4.5（管理后台）
- GET  /api/v1/knowledge/                列出所有文档
- GET  /api/v1/knowledge/stats           统计
- GET  /api/v1/knowledge/bailian/status  当前百炼 index 状态
- GET  /api/v1/knowledge/{id}            读取单篇内容
- POST /api/v1/knowledge/                上传/更新文档（JSON body）
- DELETE /api/v1/knowledge/{id}          删除
- POST /api/v1/knowledge/bailian/sync    同步到百炼（建知识库 + 上传 + 拿 knowledge_id）
"""
from __future__ import annotations
from typing import Optional, List, Dict, Set, Tuple
import logging
from pathlib import Path
from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field
from app.core.config import settings
from app.services.knowledge.manager import KnowledgeBaseManager
from app.services.knowledge.bootstrap import (
    KnowledgeBaseBootstrap,
    BootstrapResult,
    BootstrapError,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/knowledge", tags=["knowledge"])


def _get_manager() -> KnowledgeBaseManager:
    """获取 knowledge 目录管理器"""
    return KnowledgeBaseManager(knowledge_dir=settings.knowledge_dir)


# ===== Pydantic schemas =====


class DocumentInfoResponse(BaseModel):
    id: str
    title: str
    category: str
    priority: str
    file: str
    related_intents: List[str]
    size_bytes: int
    modified_at: str


class DocumentContentResponse(BaseModel):
    id: str
    title: str
    content: str


class DocumentSaveRequest(BaseModel):
    id: str = Field(..., min_length=1, description="文档ID，如 KB-040")
    title: str = Field(..., min_length=1)
    category: str = Field(..., min_length=1)
    priority: str = Field(default="P2", pattern="^P[012]$")
    content: str = Field(..., min_length=1)
    related_intents: List[str] = Field(default_factory=list)


class StatsResponse(BaseModel):
    total: int
    by_category: dict
    by_priority: dict


class BailianIndexStatus(BaseModel):
    knowledge_id: str
    name: str
    doc_count: int
    indexed_count: int
    source_dir: str
    created_at: str
    updated_at: str
    mode: str


# ===== 路由 =====


@router.get("", response_model=List[DocumentInfoResponse])
async def list_documents():
    """列出所有知识库文档（按 ID 排序）"""
    mgr = _get_manager()
    return sorted(mgr.list_documents(), key=lambda d: d.id)


@router.get("/stats", response_model=StatsResponse)
async def stats():
    """统计：总数 / 按类别 / 按优先级"""
    return _get_manager().stats()


@router.get("/bailian/status", response_model=Optional[BailianIndexStatus])
async def bailian_status():
    """读当前百炼 index 状态（无则返回 null，HTTP 200）"""
    bs = KnowledgeBaseBootstrap.from_settings()
    return bs.status()


@router.post("/bailian/sync", response_model=BootstrapResult)
async def sync_to_bailian(
    force: bool = Query(default=False, description="强制重建（先删旧 index）"),
):
    """把本地知识库同步到百炼（创建 index + 上传所有文档 + 解析）

    幂等：默认检测 .bailian_index.json 已存在就直接返回。
    加 `?force=true` 才会删旧 + 重建。

    失败：返回 503（百炼不可用、缺 API key、文档为空）
    """
    mgr = _get_manager()
    docs = mgr.list_documents()
    if not docs:
        raise HTTPException(status_code=400, detail="知识库为空，请先上传文档")

    bs = KnowledgeBaseBootstrap.from_settings()
    try:
        result = await bs.run(docs=docs, mgr=mgr, force=force)
    except BootstrapError as e:
        logger.warning(f"sync to bailian 业务异常: {e}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception(f"sync to bailian 内部异常: {e}")
        raise HTTPException(status_code=503, detail=f"同步失败: {e}")
    return result


@router.get("/{doc_id}", response_model=DocumentContentResponse)
async def get_document(doc_id: str):
    """读单篇文档内容"""
    mgr = _get_manager()
    try:
        content = mgr.get_document_content(doc_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"document not found: {doc_id}")
    # 找到 title
    docs = {d.id: d for d in mgr.list_documents()}
    title = docs[doc_id].title if doc_id in docs else doc_id
    return {"id": doc_id, "title": title, "content": content}


@router.post("", response_model=DocumentInfoResponse, status_code=status.HTTP_201_CREATED)
async def save_document(body: DocumentSaveRequest):
    """上传或更新一篇文档"""
    mgr = _get_manager()
    info = mgr.save_uploaded_document(
        doc_id=body.id,
        title=body.title,
        category=body.category,
        priority=body.priority,
        content=body.content,
        related_intents=body.related_intents,
    )
    logger.info(f"saved document {info.id} ({info.size_bytes} bytes)")
    return info


@router.delete("/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(doc_id: str):
    """删除一篇文档"""
    mgr = _get_manager()
    try:
        mgr.delete_document(doc_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"document not found: {doc_id}")
