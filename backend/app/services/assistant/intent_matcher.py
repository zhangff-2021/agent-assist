"""
intent_matcher.py - 意图模板匹配器
对应 v2.1 §4.4.1（意图识别）

设计：
- 关键词匹配（substring 包含），按 priority P0 > P1 > P2 排序
- 第一个命中即返回
- 后续可加 semantic embedding 升级（当前 MVP 不做）
"""

from __future__ import annotations
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, List, Dict, Set, Tuple

logger = logging.getLogger(__name__)

_PRIORITY_ORDER = {"P0": 0, "P1": 1, "P2": 2}


@dataclass
class MatchResult:
    """意图匹配结果"""
    intent_id: str
    intent_name: str
    category: str
    priority: str
    matched_keyword: str
    confidence: float
    template_script: dict
    knowledge_card: dict


class IntentMatcher:
    """意图模板加载 + 关键词匹配"""

    def __init__(self, templates_path: str) -> None:
        self._templates_path = Path(templates_path)
        if not self._templates_path.exists():
            raise FileNotFoundError(f"Intent templates not found: {templates_path}")

        try:
            raw = self._templates_path.read_text(encoding="utf-8")
            data = json.loads(raw)
        except json.JSONDecodeError as e:
            raise ValueError(f"Intent templates JSON invalid: {e}") from e

        intents = data.get("intents", [])
        # 按 P0 > P1 > P2 稳定排序（同优先级保持原顺序）
        self._intents = sorted(
            intents,
            key=lambda x: _PRIORITY_ORDER.get(x.get("priority", "P2"), 99),
        )
        logger.info(f"[IntentMatcher] loaded {len(self._intents)} intents from {templates_path}")

    @property
    def intent_count(self) -> int:
        return len(self._intents)

    def match(self, text: str) -> Optional[MatchResult]:
        """
        给客户一句转写，返回第一个命中的意图（按 P0 > P1 > P2 优先级）

        匹配规则：trigger_keywords 任一在 text 中 substring 出现
        """
        if not text:
            return None

        for intent in self._intents:
            keywords = intent.get("trigger_keywords", []) or []
            for kw in keywords:
                if kw and kw in text:
                    return MatchResult(
                        intent_id=intent["id"],
                        intent_name=intent["name"],
                        category=intent.get("category", ""),
                        priority=intent.get("priority", "P2"),
                        matched_keyword=kw,
                        confidence=1.0,  # keyword 命中视为确定
                        template_script=intent.get("template_script", {}),
                        knowledge_card=intent.get("knowledge_card", {}),
                    )
        return None
