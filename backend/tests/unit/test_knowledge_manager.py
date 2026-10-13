"""
test_knowledge_manager.py - 知识库管理单测
"""
from __future__ import annotations
import json
import pytest
from pathlib import Path
from app.services.knowledge.manager import KnowledgeBaseManager, DocumentInfo


@pytest.fixture
def knowledge_dir(tmp_path) -> Path:
    """临时知识库目录：2 篇 md + manifest.json"""
    docs_dir = tmp_path / "knowledge"
    docs_dir.mkdir()
    (docs_dir / "KB-001_车险.md").write_text(
        "# 车险报案\n\n第一现场报案标准 SOP 内容。",
        encoding="utf-8",
    )
    (docs_dir / "KB-002_寿险.md").write_text(
        "# 寿险退保\n\n犹豫期退保操作指引内容。",
        encoding="utf-8",
    )
    manifest = {
        "total": 2,
        "by_category": {"车险": 1, "寿险": 1},
        "docs": [
            {"id": "KB-001", "title": "车险报案", "category": "车险", "priority": "P0", "file": "KB-001_车险.md", "related_intents": ["INT-CAR-001"]},
            {"id": "KB-002", "title": "寿险退保", "category": "寿险", "priority": "P0", "file": "KB-002_寿险.md", "related_intents": ["INT-LIFE-021"]},
        ],
    }
    (docs_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return docs_dir


# ===== list_documents =====


def test_list_returns_all_documents(knowledge_dir):
    mgr = KnowledgeBaseManager(knowledge_dir=knowledge_dir)
    docs = mgr.list_documents()
    assert len(docs) == 2
    ids = {d.id for d in docs}
    assert ids == {"KB-001", "KB-002"}


def test_list_includes_file_size_and_modified_time(knowledge_dir):
    mgr = KnowledgeBaseManager(knowledge_dir=knowledge_dir)
    docs = mgr.list_documents()
    for d in docs:
        assert d.size_bytes > 0
        assert d.modified_at  # ISO 时间字符串


def test_init_raises_when_manifest_missing(tmp_path):
    with pytest.raises(FileNotFoundError):
        KnowledgeBaseManager(knowledge_dir=tmp_path / "empty")


def test_list_skips_documents_whose_file_is_missing(knowledge_dir, caplog):
    # 删除其中一个 md 文件
    (knowledge_dir / "KB-001_车险.md").unlink()
    mgr = KnowledgeBaseManager(knowledge_dir=knowledge_dir)
    docs = mgr.list_documents()
    assert len(docs) == 1
    assert docs[0].id == "KB-002"


# ===== get_document_content =====


def test_get_content_returns_file_text(knowledge_dir):
    mgr = KnowledgeBaseManager(knowledge_dir=knowledge_dir)
    content = mgr.get_document_content("KB-001")
    assert "第一现场报案标准 SOP" in content


def test_get_content_raises_for_unknown_id(knowledge_dir):
    mgr = KnowledgeBaseManager(knowledge_dir=knowledge_dir)
    with pytest.raises(KeyError):
        mgr.get_document_content("KB-999")


# ===== save_uploaded_document =====


def test_save_uploaded_document_writes_file_and_updates_manifest(knowledge_dir):
    mgr = KnowledgeBaseManager(knowledge_dir=knowledge_dir)
    info = mgr.save_uploaded_document(
        doc_id="KB-100",
        title="测试上传",
        category="通用",
        priority="P1",
        content="# 测试\n\n内容",
        related_intents=["INT-GEN-027"],
    )
    assert info.id == "KB-100"
    assert (knowledge_dir / "KB-100_测试上传.md").exists()
    # manifest 应该被更新
    manifest = json.loads((knowledge_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["total"] == 3
    assert any(d["id"] == "KB-100" for d in manifest["docs"])


def test_save_uploaded_document_overwrites_existing(knowledge_dir):
    mgr = KnowledgeBaseManager(knowledge_dir=knowledge_dir)
    mgr.save_uploaded_document(
        doc_id="KB-100", title="v1", category="通用", priority="P1", content="old",
        related_intents=[],
    )
    info = mgr.save_uploaded_document(
        doc_id="KB-100", title="v2", category="通用", priority="P1", content="new",
        related_intents=[],
    )
    assert info.title == "v2"
    content = mgr.get_document_content("KB-100")
    assert "new" in content


# ===== delete_document =====


def test_delete_document_removes_file_and_manifest_entry(knowledge_dir):
    mgr = KnowledgeBaseManager(knowledge_dir=knowledge_dir)
    mgr.delete_document("KB-001")
    assert not (knowledge_dir / "KB-001_车险.md").exists()
    docs = mgr.list_documents()
    assert {d.id for d in docs} == {"KB-002"}


def test_delete_unknown_raises_keyerror(knowledge_dir):
    mgr = KnowledgeBaseManager(knowledge_dir=knowledge_dir)
    with pytest.raises(KeyError):
        mgr.delete_document("KB-XXX")
