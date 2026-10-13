"""
bootstrap.py - 知识库百炼索引构建
对应 v2.1 §4.5（管理后台 → "同步到百炼"）

职责：
- 扫本地文档（manager.list_documents()）
- 调 BailianClient.create_knowledge_base() 拿 knowledge_id
- 持久化状态到 knowledge/.bailian_index.json
- 提供幂等的 build / 状态查询 / 强制重建

状态文件结构：
{
  "knowledge_id": "idx-xxx",
  "name": "坐席辅助知识库",
  "doc_count": 39,
  "indexed_count": 39,
  "source_dir": "D:/minimax-workspace/projects/transfer-20260901/agent-assist/knowledge",
  "created_at": "2026-08-28T10:00:00",
  "updated_at": "2026-08-28T10:00:00",
  "mode": "mock" | "real"
}
"""

from __future__ import annotations
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Set, Tuple

from app.core.config import settings
from app.services.assistant.bailian_client import BailianClient, BailianConfig
from app.services.knowledge.manager import DocumentInfo, KnowledgeBaseManager

logger = logging.getLogger(__name__)


class BootstrapError(Exception):
    """bootstrap 流程异常（对外 4xx/5xx 友好）"""
    pass


@dataclass
class BootstrapResult:
    """一次 build 的结果"""
    knowledge_id: str
    doc_count: int
    indexed_count: int
    status: str  # "created" | "exists" | "rebuilt" | "failed"

    def to_dict(self) -> dict:
        return {
            "knowledge_id": self.knowledge_id,
            "doc_count": self.doc_count,
            "indexed_count": self.indexed_count,
            "status": self.status,
        }


@dataclass
class _IndexState:
    """bailian index 状态（持久化在 .bailian_index.json）"""
    knowledge_id: str
    name: str
    doc_count: int
    indexed_count: int
    source_dir: str
    created_at: str
    updated_at: str
    mode: str  # "mock" | "real"

    def to_dict(self) -> dict:
        return {
            "knowledge_id": self.knowledge_id,
            "name": self.name,
            "doc_count": self.doc_count,
            "indexed_count": self.indexed_count,
            "source_dir": self.source_dir,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "mode": self.mode,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "_IndexState":
        return cls(
            knowledge_id=d["knowledge_id"],
            name=d.get("name", ""),
            doc_count=int(d.get("doc_count", 0)),
            indexed_count=int(d.get("indexed_count", 0)),
            source_dir=d.get("source_dir", ""),
            created_at=d.get("created_at", ""),
            updated_at=d.get("updated_at", ""),
            mode=d.get("mode", "mock"),
        )


class KnowledgeBaseBootstrap:
    """百炼知识库构建器（幂等）"""

    DEFAULT_INDEX_NAME = "坐席辅助知识库"

    def __init__(
        self,
        bailian_client: BailianClient,
        index_state_path: str | Path,
    ) -> None:
        self.bailian_client = bailian_client
        self.index_state_path = Path(index_state_path)

    # ===== 工厂 =====

    @classmethod
    def from_settings(cls) -> "KnowledgeBaseBootstrap":
        """从全局 settings 构造（知识库 router / CLI 共用）"""
        cfg = BailianConfig(
            api_key=settings.dashscope_api_key,
            workspace_id=settings.bailian_workspace_id,
            knowledge_id=settings.bailian_knowledge_id,
            chat_model=settings.bailian_chat_model,
            request_timeout=settings.bailian_request_timeout,
        )
        client = BailianClient(
            cfg,
            mock_retrieve_delay=settings.mock_retrieve_delay,
            mock_generate_delay=settings.mock_generate_delay,
        )
        return cls(
            bailian_client=client,
            index_state_path=settings.bailian_index_state_path,
        )

    # ===== 状态 I/O =====

    def _state_exists(self) -> bool:
        return self.index_state_path.exists()

    def _load_state(self) -> Optional[_IndexState]:
        if not self._state_exists():
            return None
        try:
            data = json.loads(self.index_state_path.read_text(encoding="utf-8"))
            return _IndexState.from_dict(data)
        except (json.JSONDecodeError, KeyError) as e:
            logger.warning(f"bailian_index 状态文件损坏，忽略: {e}")
            return None

    def _save_state(self, state: _IndexState) -> None:
        self.index_state_path.parent.mkdir(parents=True, exist_ok=True)
        self.index_state_path.write_text(
            json.dumps(state.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        logger.info(
            f"bailian_index 状态已保存 → {self.index_state_path} "
            f"(knowledge_id={state.knowledge_id}, mode={state.mode})"
        )

    # ===== 公共接口 =====

    def status(self) -> Optional[dict]:
        """读当前 index 状态（无则返回 None）"""
        st = self._load_state()
        return st.to_dict() if st else None

    async def run(
        self,
        docs: List[DocumentInfo],
        mgr: KnowledgeBaseManager,
        force: bool = False,
        index_name: str = DEFAULT_INDEX_NAME,
    ) -> BootstrapResult:
        """
        构建/重建百炼知识库
        - 默认幂等：已有 index 则直接返回（status="exists"）
        - force=True：删旧 + 重建（status="rebuilt" 或 "created"）
        - 失败：抛 BootstrapError
        """
        if not docs:
            raise BootstrapError("知识库为空，请先上传文档")

        current = self._load_state()
        # 幂等
        if current is not None and not force:
            logger.info(
                f"bailian_index 已存在，幂等返回: knowledge_id={current.knowledge_id}"
            )
            return BootstrapResult(
                knowledge_id=current.knowledge_id,
                doc_count=current.doc_count,
                indexed_count=current.indexed_count,
                status="exists",
            )

        # force 且已有 → 删旧
        if current is not None and force:
            try:
                await self.bailian_client.delete_knowledge_base(current.knowledge_id)
                logger.info(f"已删旧 index: {current.knowledge_id}")
            except Exception as e:
                logger.warning(f"删旧 index 失败（继续重建）: {e}")

        # 建新
        source_dir = Path(mgr._dir)  # type: ignore[attr-defined]
        doc_paths = [str(source_dir / d.file) for d in docs if (source_dir / d.file).exists()]
        if len(doc_paths) != len(docs):
            missing = len(docs) - len(doc_paths)
            logger.warning(f"{missing} 篇文档在 source_dir 下缺失，跳过")

        try:
            knowledge_id = await self.bailian_client.create_knowledge_base(
                name=index_name,
                doc_paths=doc_paths,
            )
        except Exception as e:
            logger.exception(f"create_knowledge_base 失败: {e}")
            raise BootstrapError(f"建百炼 index 失败: {e}") from e

        # 持久化
        now = datetime.now().isoformat(timespec="seconds")
        new_state = _IndexState(
            knowledge_id=knowledge_id,
            name=index_name,
            doc_count=len(docs),
            indexed_count=len(doc_paths),
            source_dir=str(source_dir),
            created_at=current.created_at if current and not force else now,
            updated_at=now,
            mode="mock" if self.bailian_client._cfg.is_mock else "real",  # type: ignore[attr-defined]
        )
        self._save_state(new_state)

        status = "rebuilt" if (force and current is not None) else "created"
        logger.info(
            f"bailian_index 构建完成: status={status} "
            f"knowledge_id={knowledge_id} doc_count={len(docs)}"
        )
        return BootstrapResult(
            knowledge_id=knowledge_id,
            doc_count=len(docs),
            indexed_count=len(doc_paths),
            status=status,
        )
