"""
manager.py - 知识库管理
对应：客户从我们界面管理知识库（列出 / 上传 / 删除 / 查看）
文档存储：G:\\workspace\\agent-assist\\knowledge\\*.md
索引：knowledge/manifest.json（生成时维护，运行时也允许手工编辑）
"""

from __future__ import annotations
import json
import logging
import re
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Set, Tuple

logger = logging.getLogger(__name__)


@dataclass
class DocumentInfo:
    """单篇文档元数据"""
    id: str
    title: str
    category: str
    priority: str
    file: str  # 文件名（相对 knowledge_dir）
    related_intents: List[str] = field(default_factory=list)
    size_bytes: int = 0
    modified_at: str = ""

    @property
    def file_path(self) -> str:
        return self.file


# 标题安全化：去掉文件系统禁字符
_SAFE = re.compile(r"[^A-Za-z0-9_\-\u4e00-\u9fff]+")
def _safe_title(title: str) -> str:
    return _SAFE.sub("_", title).strip("_")[:40] or "untitled"


class KnowledgeBaseManager:
    """知识库管理（单实例、无网络）"""

    def __init__(self, knowledge_dir: str | Path) -> None:
        self._dir = Path(knowledge_dir)
        self._manifest_path = self._dir / "manifest.json"
        if not self._manifest_path.exists():
            raise FileNotFoundError(f"manifest.json not found: {self._manifest_path}")

    # ===== 内部 =====

    def _load_manifest(self) -> dict:
        return json.loads(self._manifest_path.read_text(encoding="utf-8"))

    def _save_manifest(self, manifest: dict) -> None:
        self._manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _entry_by_id(self, manifest: dict, doc_id: str) -> Optional[dict]:
        for d in manifest.get("docs", []):
            if d.get("id") == doc_id:
                return d
        return None

    # ===== 列出 =====

    def list_documents(self) -> List[DocumentInfo]:
        """列出所有文档（跳过文件已不存在的条目，但保留 manifest 里的元数据）"""
        manifest = self._load_manifest()
        out: List[DocumentInfo] = []
        for d in manifest.get("docs", []):
            file_path = self._dir / d["file"]
            if not file_path.exists():
                logger.warning(f"manifest 指向的文档不存在: {d.get('file')}")
                continue
            stat = file_path.stat()
            out.append(
                DocumentInfo(
                    id=d["id"],
                    title=d.get("title", ""),
                    category=d.get("category", ""),
                    priority=d.get("priority", "P2"),
                    file=d["file"],
                    related_intents=d.get("related_intents", []) or [],
                    size_bytes=stat.st_size,
                    modified_at=datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds"),
                )
            )
        return out

    # ===== 读取 =====

    def get_document_content(self, doc_id: str) -> str:
        """读某篇文档的正文"""
        manifest = self._load_manifest()
        entry = self._entry_by_id(manifest, doc_id)
        if entry is None:
            raise KeyError(f"document not found: {doc_id}")
        return (self._dir / entry["file"]).read_text(encoding="utf-8")

    # ===== 上传 / 更新 =====

    def save_uploaded_document(
        self,
        doc_id: str,
        title: str,
        category: str,
        priority: str,
        content: str,
        related_intents: List[str] | None = None,
    ) -> DocumentInfo:
        """保存/覆盖一篇文档（前端上传的入口）"""
        manifest = self._load_manifest()
        safe = _safe_title(title)
        filename = f"{doc_id}_{safe}.md"
        # 写文件
        out_path = self._dir / filename
        # 加 metadata header
        header = (
            f"# {title}\n\n"
            f"**文档ID**: {doc_id}\n"
            f"**类别**: {category}\n"
            f"**优先级**: {priority}\n"
            f"**关联意图**: {', '.join(related_intents or [])}\n"
            f"**更新日期**: {datetime.now().strftime('%Y-%m-%d')}\n\n---\n\n"
        )
        out_path.write_text(header + content, encoding="utf-8")

        # 更新 manifest
        entry = {
            "id": doc_id,
            "title": title,
            "category": category,
            "priority": priority,
            "file": filename,
            "related_intents": related_intents or [],
        }
        existing = self._entry_by_id(manifest, doc_id)
        if existing is not None:
            # 删旧文件（如果文件名变了）
            if existing["file"] != filename and (self._dir / existing["file"]).exists():
                (self._dir / existing["file"]).unlink()
            existing.update(entry)
        else:
            manifest.setdefault("docs", []).append(entry)
        manifest["total"] = len(manifest["docs"])
        # 聚合统计
        manifest["by_category"] = {}
        manifest["by_priority"] = {}
        for d in manifest["docs"]:
            manifest["by_category"][d["category"]] = manifest["by_category"].get(d["category"], 0) + 1
            manifest["by_priority"][d["priority"]] = manifest["by_priority"].get(d["priority"], 0) + 1
        self._save_manifest(manifest)
        stat = out_path.stat()
        return DocumentInfo(
            id=doc_id, title=title, category=category, priority=priority,
            file=filename, related_intents=related_intents or [],
            size_bytes=stat.st_size,
            modified_at=datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds"),
        )

    # ===== 删除 =====

    def delete_document(self, doc_id: str) -> None:
        """删除一篇文档"""
        manifest = self._load_manifest()
        entry = self._entry_by_id(manifest, doc_id)
        if entry is None:
            raise KeyError(f"document not found: {doc_id}")
        file_path = self._dir / entry["file"]
        if file_path.exists():
            file_path.unlink()
        manifest["docs"] = [d for d in manifest["docs"] if d.get("id") != doc_id]
        manifest["total"] = len(manifest["docs"])
        # 重算 by_*
        manifest["by_category"] = {}
        manifest["by_priority"] = {}
        for d in manifest["docs"]:
            manifest["by_category"][d["category"]] = manifest["by_category"].get(d["category"], 0) + 1
            manifest["by_priority"][d["priority"]] = manifest["by_priority"].get(d["priority"], 0) + 1
        self._save_manifest(manifest)
        logger.info(f"deleted document {doc_id}")

    # ===== 统计 =====

    def stats(self) -> dict:
        manifest = self._load_manifest()
        return {
            "total": manifest.get("total", 0),
            "by_category": manifest.get("by_category", {}),
            "by_priority": manifest.get("by_priority", {}),
        }
