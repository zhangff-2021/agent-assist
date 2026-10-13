"""
build_bailian_kb.py - CLI 入口：把本地知识库同步到百炼

用法：
    py scripts/build_bailian_kb.py                # 幂等 build（有就返回 current）
    py scripts/build_bailian_kb.py --force       # 强制重建
    py scripts/build_bailian_kb.py --status      # 只看当前状态
    py scripts/build_bailian_kb.py --index-name "我的坐席库"

说明：
- mock 模式（DASHSCOPE_API_KEY 为空 + knowledge_id 含 "mock"）下，
  不会真发请求，会生成 fake knowledge_id 写进 .bailian_index.json
- 联调真百炼时：先把 .env 的 DASHSCOPE_API_KEY 填好，再把
  settings.bailian_knowledge_id 改成空（或真值），再跑本脚本
"""
from __future__ import annotations
import argparse
import asyncio
import json
import sys
from pathlib import Path

# 让脚本能 import app.*
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.core.config import settings  # noqa: E402
from app.services.knowledge.manager import KnowledgeBaseManager  # noqa: E402
from app.services.knowledge.bootstrap import KnowledgeBaseBootstrap, BootstrapError  # noqa: E402


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="把本地知识库同步到百炼（生成 knowledge_id 并持久化）"
    )
    p.add_argument("--force", action="store_true", help="强制重建（先删旧 index）")
    p.add_argument("--status", action="store_true", help="只读当前 index 状态，不建")
    p.add_argument(
        "--index-name",
        default=KnowledgeBaseBootstrap.DEFAULT_INDEX_NAME,
        help=f"百炼 index 名称（默认: {KnowledgeBaseBootstrap.DEFAULT_INDEX_NAME}）",
    )
    return p.parse_args()


def show_status(bs: KnowledgeBaseBootstrap) -> int:
    state = bs.status()
    if state is None:
        print("[status] 当前无 index（从未 build 或已删）")
        return 0
    print("[status] 当前百炼 index:")
    print(json.dumps(state, ensure_ascii=False, indent=2))
    return 0


async def main() -> int:
    args = parse_args()
    bs = KnowledgeBaseBootstrap.from_settings()

    if args.status:
        return show_status(bs)

    # 检查 knowledge 目录
    knowledge_dir = Path(settings.knowledge_dir)
    if not (knowledge_dir / "manifest.json").exists():
        print(f"[error] 知识库 manifest.json 不存在: {knowledge_dir / 'manifest.json'}")
        return 1

    mgr = KnowledgeBaseManager(knowledge_dir=knowledge_dir)
    docs = mgr.list_documents()
    print(f"[build] 扫描到 {len(docs)} 篇文档（{knowledge_dir}）")

    # 显示 mode
    is_mock = bs.bailian_client._cfg.is_mock  # type: ignore[attr-defined]
    mode = "MOCK" if is_mock else "REAL"
    print(f"[build] 当前模式: {mode} (workspace={bs.bailian_client._cfg.workspace_id})")  # type: ignore[attr-defined]
    if is_mock and not args.force:
        # 提示一下
        pass

    try:
        result = await bs.run(docs=docs, mgr=mgr, force=args.force, index_name=args.index_name)
    except BootstrapError as e:
        print(f"[error] {e}")
        return 2
    except Exception as e:
        print(f"[error] 内部异常: {e}")
        return 3

    print(f"[build] 完成: status={result.status}")
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    print(f"[build] 状态已持久化到: {bs.index_state_path}")
    return 0


if __name__ == "__main__":
    rc = asyncio.run(main())
    sys.exit(rc)
