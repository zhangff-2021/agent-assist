"""
test_knowledge_bootstrap.py - KnowledgeBaseBootstrap 单元测试

测试目标（mock 模式）：
1. 文档为空 → 抛 ValueError
2. run() 走 mock → 拿到 fake knowledge_id
3. run() 写入 .bailian_index.json 持久化
4. 幂等：第二次 run() 不重建，直接返回 current
5. force=True → 删旧 + 重建
6. real 模式 + 无 API key → ValueError

接口约定（被 knowledge.py router 调用）：
- KnowledgeBaseBootstrap(bailian_client, index_state_path)
- KnowledgeBaseBootstrap.from_settings()  classmethod
- async run(docs: List[DocumentInfo], mgr: KnowledgeBaseManager, force=False) -> BootstrapResult
- BootstrapResult(knowledge_id, doc_count, indexed_count, status)
"""
from __future__ import annotations

import json
import pytest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

from app.services.knowledge.bootstrap import (
    KnowledgeBaseBootstrap,
    BootstrapResult,
    BootstrapError,
)
from app.services.assistant.bailian_client import BailianClient, BailianConfig
from app.services.knowledge.manager import DocumentInfo, KnowledgeBaseManager


# ===== Fixtures =====


def _make_doc(doc_id: str = "KB-001", title: str = "测试文档") -> DocumentInfo:
    return DocumentInfo(
        id=doc_id,
        title=title,
        category="通用",
        priority="P0",
        file=f"{doc_id}_test.md",
        related_intents=["INT-X"],
        size_bytes=1024,
        modified_at="2026-08-28T10:00:00",
    )


@pytest.fixture
def mock_bailian() -> BailianClient:
    """mock 模式的 BailianClient（knowledge_id 含 'mock' 自动走 mock 分支）"""
    cfg = BailianConfig(
        api_key="",
        workspace_id="ws-mock-0000",
        knowledge_id="idx-mock-bootstrap-test",
    )
    return BailianClient(cfg)


@pytest.fixture
def tmp_index_path(tmp_path: Path) -> Path:
    return tmp_path / ".bailian_index.json"


@pytest.fixture
def mock_mgr(tmp_path: Path) -> KnowledgeBaseManager:
    """构造一个临时目录的 manager + 写好 manifest.json"""
    # manifest
    manifest = {
        "version": 1,
        "total": 1,
        "by_category": {"通用": 1},
        "by_priority": {"P0": 1},
        "docs": [
            {
                "id": "KB-001",
                "title": "测试文档",
                "category": "通用",
                "priority": "P0",
                "file": "KB-001_test.md",
                "related_intents": ["INT-X"],
            }
        ],
    }
    (tmp_path / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    # 写一篇假文档
    (tmp_path / "KB-001_test.md").write_text("# 测试\n\n内容", encoding="utf-8")
    return KnowledgeBaseManager(knowledge_dir=tmp_path)


# ===== Tests =====


def test_bootstrap_construct(mock_bailian: BailianClient, tmp_index_path: Path):
    """构造：基本字段不抛异常"""
    bs = KnowledgeBaseBootstrap(
        bailian_client=mock_bailian,
        index_state_path=tmp_index_path,
    )
    assert bs.bailian_client is mock_bailian
    assert bs.index_state_path == tmp_index_path


def test_bootstrap_from_settings():
    """from_settings classmethod 可用"""
    bs = KnowledgeBaseBootstrap.from_settings()
    assert bs is not None
    # settings.bailian_knowledge_id 默认是 "idx-mock-0000"，会触发 mock 分支
    # 所以 bailian_client 应能用
    assert bs.bailian_client is not None


@pytest.mark.asyncio(loop_scope="session")
async def test_bootstrap_run_empty_docs_raises(
    mock_bailian: BailianClient,
    tmp_index_path: Path,
    mock_mgr: KnowledgeBaseManager,
):
    """空文档列表 → BootstrapError"""
    bs = KnowledgeBaseBootstrap(
        bailian_client=mock_bailian,
        index_state_path=tmp_index_path,
    )
    with pytest.raises(BootstrapError, match="知识库为空"):
        await bs.run(docs=[], mgr=mock_mgr)


@pytest.mark.asyncio(loop_scope="session")
async def test_bootstrap_run_mock_creates_fake_index(
    mock_bailian: BailianClient,
    tmp_index_path: Path,
    mock_mgr: KnowledgeBaseManager,
):
    """mock 模式：run() 拿到 fake knowledge_id + 写 .bailian_index.json"""
    bs = KnowledgeBaseBootstrap(
        bailian_client=mock_bailian,
        index_state_path=tmp_index_path,
    )
    docs = mock_mgr.list_documents()
    assert len(docs) == 1, "fixture 应有 1 篇文档"

    result = await bs.run(docs=docs, mgr=mock_mgr)

    assert isinstance(result, BootstrapResult)
    assert result.knowledge_id, "应拿到 knowledge_id"
    assert "mock" in result.knowledge_id.lower(), "mock 模式的 knowledge_id 应含 'mock'"
    assert result.doc_count == 1
    assert result.indexed_count == 1
    assert result.status == "created"

    # 持久化文件
    assert tmp_index_path.exists(), ".bailian_index.json 应被写入"
    state = json.loads(tmp_index_path.read_text(encoding="utf-8"))
    assert state["knowledge_id"] == result.knowledge_id
    assert state["doc_count"] == 1
    assert state["mode"] == "mock"


@pytest.mark.asyncio(loop_scope="session")
async def test_bootstrap_idempotent_returns_current(
    mock_bailian: BailianClient,
    tmp_index_path: Path,
    mock_mgr: KnowledgeBaseManager,
):
    """幂等：第二次 run() 不重建，直接返回 current state"""
    bs = KnowledgeBaseBootstrap(
        bailian_client=mock_bailian,
        index_state_path=tmp_index_path,
    )
    docs = mock_mgr.list_documents()

    # 第一次：建
    r1 = await bs.run(docs=docs, mgr=mock_mgr)
    assert r1.status == "created"
    first_id = r1.knowledge_id

    # 第二次：不 force
    r2 = await bs.run(docs=docs, mgr=mock_mgr)
    assert r2.status == "exists"
    assert r2.knowledge_id == first_id, "幂等：应返回已有 index_id"


@pytest.mark.asyncio(loop_scope="session")
async def test_bootstrap_force_rebuild(
    mock_bailian: BailianClient,
    tmp_index_path: Path,
    mock_mgr: KnowledgeBaseManager,
):
    """force=True → 删旧 + 重建"""
    bs = KnowledgeBaseBootstrap(
        bailian_client=mock_bailian,
        index_state_path=tmp_index_path,
    )
    docs = mock_mgr.list_documents()

    r1 = await bs.run(docs=docs, mgr=mock_mgr)
    first_id = r1.knowledge_id

    # force rebuild
    r2 = await bs.run(docs=docs, mgr=mock_mgr, force=True)
    assert r2.status == "rebuilt"
    assert r2.knowledge_id != "", "重建后应拿到新 knowledge_id"
    # mock 模式下 create/delete 是 stub，可能 id 一样也可能不一样 —— 这里只检查 status


@pytest.mark.asyncio(loop_scope="session")
async def test_bootstrap_status_no_index(
    mock_bailian: BailianClient,
    tmp_index_path: Path,
):
    """status() 在无 index 时返回 None"""
    bs = KnowledgeBaseBootstrap(
        bailian_client=mock_bailian,
        index_state_path=tmp_index_path,
    )
    assert bs.status() is None


@pytest.mark.asyncio(loop_scope="session")
async def test_bootstrap_status_after_build(
    mock_bailian: BailianClient,
    tmp_index_path: Path,
    mock_mgr: KnowledgeBaseManager,
):
    """build 后 status() 返回当前 state"""
    bs = KnowledgeBaseBootstrap(
        bailian_client=mock_bailian,
        index_state_path=tmp_index_path,
    )
    docs = mock_mgr.list_documents()
    r = await bs.run(docs=docs, mgr=mock_mgr)

    state = bs.status()
    assert state is not None
    assert state["knowledge_id"] == r.knowledge_id
    assert state["doc_count"] == r.doc_count


def test_bootstrap_real_mode_without_api_key_raises(tmp_index_path: Path):
    """真模式 + 无 API key → 构造时抛 ValueError（BailianClient 自己抛）"""
    cfg = BailianConfig(
        api_key="",  # 空
        workspace_id="ws-real-0001",
        knowledge_id="idx-real-0001",  # 不含 "mock" → 真模式
    )
    with pytest.raises(ValueError, match="api_key"):
        BailianClient(cfg)
