"""
test_template_reply.py - 模板话术拼装器单测
"""
from __future__ import annotations
import pytest
from app.services.assistant.intent_matcher import MatchResult
from app.services.assistant.template_reply import TemplateReplyProvider, AssistantRecommendation


def _make_result(
    intent_id="INT-CAR-001",
    name="车险出险报案（第一现场）",
    category="车险",
    priority="P0",
    matched="追尾",
    script=None,
    card=None,
) -> MatchResult:
    return MatchResult(
        intent_id=intent_id,
        intent_name=name,
        category=category,
        priority=priority,
        matched_keyword=matched,
        confidence=1.0,
        template_script=script or {
            "opening": "您好，{先生/女士}，非常理解您现在的心情。",
            "main": "请问事故发生的时间、地点？",
            "closing": "查勘员 30 分钟内联系您。",
        },
        knowledge_card=card or {
            "title": "车险第一现场报案标准 SOP",
            "key_points": ["核实保单号", "确认人员伤亡", "保护现场"],
        },
    )


def test_build_full_text_combines_opening_main_closing():
    """完整话术 = opening + main + closing"""
    r = _make_result()
    rec = TemplateReplyProvider.build(r)
    text = rec.suggested_reply
    assert "非常理解您现在的心情" in text
    assert "请问事故发生的时间、地点" in text
    assert "查勘员 30 分钟内联系您" in text


def test_build_includes_knowledge_card():
    """推荐应包含知识卡"""
    r = _make_result()
    rec = TemplateReplyProvider.build(r)
    assert rec.knowledge_card is not None
    assert rec.knowledge_card["title"] == "车险第一现场报案标准 SOP"
    assert len(rec.knowledge_card["key_points"]) == 3


def test_build_sets_source_template():
    """source 标记是模板，方便前端区分 T0/T2 等级"""
    r = _make_result()
    rec = TemplateReplyProvider.build(r)
    assert rec.source == "template"
    assert rec.intent_id == "INT-CAR-001"
    assert rec.intent_name == "车险出险报案（第一现场）"
    assert rec.priority == "P0"
    assert rec.matched_keyword == "追尾"


def test_build_passes_template_script_parts():
    """TemplateReplyProvider.build 也保留分段话术，前端可分别用"""
    r = _make_result()
    rec = TemplateReplyProvider.build(r)
    assert "opening" in rec.template_script
    assert "main" in rec.template_script
    assert "closing" in rec.template_script


# ===== persist_template_log =====


class _FakeDb:
    def __init__(self):
        self.added = []
        self.committed = False

    def add(self, obj):
        self.added.append(obj)

    async def commit(self):
        self.committed = True


import pytest


@pytest.mark.asyncio
async def test_persist_template_log_writes_interaction_log():
    """模板路径同步落库：写 1 条 assistant_interaction_log（与 RAG 对称）"""
    rec = TemplateReplyProvider.build(_make_result())
    db = _FakeDb()
    await TemplateReplyProvider.persist_template_log(
        db=db,
        session_id="sess_template_001",
        query="我车被追尾了",
        seq=7,
        role="CUSTOMER",
        rec=rec,
    )
    assert db.committed is True
    assert len(db.added) == 1
    log = db.added[0]
    assert log.session_id == "sess_template_001"
    assert log.seq == 7
    assert log.role == "CUSTOMER"
    assert log.is_final is True
    assert log.ai_intent == "INT-CAR-001"
    assert log.ai_recommended_knowledge == []  # 模板路径不引 RAG chunks
    assert log.ai_generated_reply == rec.suggested_reply
    assert log.rag_task_id is None


@pytest.mark.asyncio
async def test_persist_template_log_passes_agent_role():
    """role=AGENT 也能正确传"""
    rec = TemplateReplyProvider.build(_make_result())
    db = _FakeDb()
    await TemplateReplyProvider.persist_template_log(
        db=db, session_id="s", query="q", seq=1, role="AGENT", rec=rec
    )
    assert db.added[0].role == "AGENT"
