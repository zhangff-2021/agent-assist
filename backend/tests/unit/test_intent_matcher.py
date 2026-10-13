"""
test_intent_matcher.py - 意图匹配器单测
对应 v2.1 §4.4.1（意图识别）
"""
from __future__ import annotations
import pytest
import json
from pathlib import Path
from app.services.assistant.intent_matcher import IntentMatcher, MatchResult


# ===== 测试数据 fixture =====

SAMPLE_TEMPLATES = {
    "version": "test",
    "intents": [
        {
            "id": "INT-CAR-001",
            "category": "车险",
            "name": "车险出险报案（第一现场）",
            "priority": "P0",
            "trigger_keywords": ["出险", "事故", "撞了", "追尾", "刮蹭", "报案", "现场"],
            "trigger_mode": "hybrid",
            "template_script": {
                "opening": "您好，{先生/女士}，非常理解您现在的心情，请先保持冷静。",
                "main": "请问事故发生的时间、地点、对方车辆车牌号？",
                "closing": "查勘员会在 30 分钟内联系您。",
            },
            "knowledge_card": {
                "title": "车险第一现场报案标准 SOP",
                "key_points": ["核实保单号", "确认人员伤亡", "保护现场"],
            },
        },
        {
            "id": "INT-CAR-002",
            "category": "车险",
            "name": "车险理赔进度查询",
            "priority": "P1",
            "trigger_keywords": ["理赔进度", "赔款到账", "多久到账", "审核"],
            "trigger_mode": "keyword",
            "template_script": {
                "opening": "您好，我帮您查询一下。",
                "main": "请提供保单号或报案号。",
                "closing": "查到后第一时间通知您。",
            },
            "knowledge_card": {
                "title": "理赔进度查询 SOP",
                "key_points": ["核对身份", "查询系统", "告知时效"],
            },
        },
        {
            "id": "INT-LIFE-011",
            "category": "寿险",
            "name": "寿险理赔（身故）",
            "priority": "P0",
            "trigger_keywords": ["身故", "去世", "过世", "不在了", "死亡"],
            "trigger_mode": "hybrid",
            "template_script": {
                "opening": "非常抱歉听到这个消息，请您节哀。",
                "main": "请问您是被保险人的什么人？",
                "closing": "我们会安排专人协助您办理理赔。",
            },
            "knowledge_card": {
                "title": "寿险身故理赔 SOP",
                "key_points": ["核实受益人", "收集死亡证明", "指引材料"],
            },
        },
        {
            "id": "INT-GEN-022",
            "category": "通用",
            "name": "投诉处理",
            "priority": "P2",
            "trigger_keywords": ["投诉", "差评", "不满意", "态度差", "推诿", "处理不了"],
            "trigger_mode": "keyword",
            "template_script": {
                "opening": "非常抱歉给您带来不好的体验。",
                "main": "请告诉我具体的情况，我帮您记录反馈。",
                "closing": "我们会在 24 小时内回复您。",
            },
            "knowledge_card": {
                "title": "投诉处理 SOP",
                "key_points": ["倾听", "记录", "升级"],
            },
        },
    ],
}


@pytest.fixture
def templates_path(tmp_path, monkeypatch):
    """写一份临时模板 JSON 并返回路径"""
    p = tmp_path / "templates.json"
    p.write_text(json.dumps(SAMPLE_TEMPLATES, ensure_ascii=False), encoding="utf-8")
    return str(p)


@pytest.fixture
def matcher(templates_path) -> IntentMatcher:
    return IntentMatcher(templates_path=templates_path)


# ===== 测试用例 =====


def test_loads_all_intents(matcher):
    """应该加载 4 个意图模板"""
    assert matcher.intent_count == 4


def test_match_returns_none_when_no_keyword(matcher):
    """没关键词命中时返回 None"""
    r = matcher.match("今天天气真好")
    assert r is None


def test_match_car_accident(matcher):
    """客户说'被追尾'应该匹配 INT-CAR-001"""
    r = matcher.match("我刚才在高速被追尾了")
    assert r is not None
    assert r.intent_id == "INT-CAR-001"
    assert r.category == "车险"
    assert r.intent_name == "车险出险报案（第一现场）"
    assert r.matched_keyword == "追尾"
    assert r.confidence == 1.0  # keyword 命中是确定


def test_match_claim_progress(matcher):
    """客户问'赔款多久到账'应该匹配 INT-CAR-002"""
    r = matcher.match("我的赔款到账了吗？大概多久到账？")
    assert r is not None
    assert r.intent_id == "INT-CAR-002"
    # "赔款到账" 在 keywords 列表中靠前，先命中
    assert r.matched_keyword in ["赔款到账", "多久到账"]


def test_match_life_death(matcher):
    """寿险身故匹配"""
    r = matcher.match("我父亲上周过世了，买了寿险，怎么理赔？")
    assert r is not None
    assert r.intent_id == "INT-LIFE-011"
    assert r.matched_keyword in ["过世", "去世"]


def test_p0_priority_over_p1_p2(matcher):
    """P0 应该比 P1/P2 优先（即使文本里同时含两类关键词）"""
    # "投诉" 是 P2；"追尾" 是 P0；文本里都出现时 P0 赢
    r = matcher.match("我车被追尾了，对处理结果不满意，我要投诉！")
    assert r is not None
    assert r.intent_id == "INT-CAR-001"  # P0 优先


def test_match_template_has_full_script(matcher):
    """命中的结果应包含完整话术和知识卡"""
    r = matcher.match("我车撞了，需要报案")
    assert r is not None
    assert r.template_script is not None
    assert "opening" in r.template_script
    assert "main" in r.template_script
    assert "closing" in r.template_script
    assert r.knowledge_card is not None
    assert r.knowledge_card["title"] == "车险第一现场报案标准 SOP"


def test_missing_file_raises():
    """模板文件不存在时应该清晰报错"""
    with pytest.raises(FileNotFoundError):
        IntentMatcher(templates_path="/nonexistent/templates.json")


def test_malformed_json_raises(tmp_path):
    """模板 JSON 损坏时应该清晰报错"""
    p = tmp_path / "bad.json"
    p.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(ValueError, match="JSON"):
        IntentMatcher(templates_path=str(p))
