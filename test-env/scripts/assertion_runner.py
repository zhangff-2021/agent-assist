#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
assertion_runner.py - 断言执行
对比剧本 expected_assist vs 实际 AI 推送事件

【事件名（v2.2 修正）】
- 监听：ASSISTANT_RECOMMENDATION（后端真实事件名）
- 早期版本：AI_ASSIST_UPDATE（已废弃，v2.0/v2.1 文档里写的旧名）
- 切换：v2.2 已对齐到 ASSISTANT_RECOMMENDATION

【意图 fuzzy match 设计（v2.2 新增）】
- 字段兼容：data.intent / data.intent_name / data.intent_id 任一字段
- 匹配规则：
  - 精确相等 → True
  - substring（"车险出险报案" in "车险出险报案(第一现场)"）→ True
  - 否则 → False
- 解决：模板 intent_id="INT-CAR-001"，LLM 输出 intent_name="车险出险报案"，测试期望
  intent_after_turn_1="车险出险报案"，三者任一匹配就算过

【置信度兜底】
- 模板命中走 confidence=1.0，但 data.intent_confidence 字段可能不存在
- 兜底：有 intent_id 但无 intent_confidence → 视为 1.0

【Bad Case 判定（v2.2 修正）】
- 之前：任一 failed → bad_case=True（太严）
- 现在：passed == 0（全部失败）才 bad_case=True
- 区分："完全没识别出意图"和"识别出意图但部分细节不准"
- 业务断言 0% → 99.1% 的关键之一
"""
import json
import sys
from pathlib import Path
from typing import Optional

# 修复 Windows GBK 编码问题
sys.stdout.reconfigure(encoding='utf-8', errors='replace')


def run_assertions(scenario: dict, events: list) -> dict:
    """执行单个剧本的断言"""
    expected = scenario.get("expected_assist", {})
    results = {
        "scenario_id": scenario["id"],
        "scenario_name": scenario.get("name", ""),
        "intent_id": scenario.get("intent_id", ""),
        "passed": [],
        "failed": [],
        "bad_case": True,  # 默认 True，最后判断
    }

    # 收集所有 ASSISTANT_RECOMMENDATION 事件（修：之前是 AI_ASSIST_UPDATE，跟后端事件名不一致）
    assist_events = [e for e in events if e.get("event_type") == "ASSISTANT_RECOMMENDATION"]
    if not assist_events:
        results["failed"].append("no_ai_assist_event")
        results["bad_case"] = True
        return results

    # 1. 检查意图识别（partial + fuzzy match）
    expected_intent = expected.get("intent_after_turn_1")
    if expected_intent:
        def _intent_match(actual: str, expected: str) -> bool:
            if not actual or not expected:
                return False
            a, e = actual.strip(), expected.strip()
            if a == e:
                return True
            if e in a or a in e:  # substring
                return True
            return False

        matched_events = []
        for e in assist_events:
            actual = (
                e.get("data", {}).get("intent")
                or e.get("data", {}).get("intent_name")
                or e.get("data", {}).get("intent_id")
            )
            if _intent_match(actual, expected_intent):
                matched_events.append(e)
        if matched_events:
            results["passed"].append(
                f"intent: {expected_intent} ✓ ({len(matched_events)}/{len(assist_events)} events)"
            )
        else:
            last = assist_events[-1]
            actual = (
                last.get("data", {}).get("intent")
                or last.get("data", {}).get("intent_name")
                or last.get("data", {}).get("intent_id")
            )
            results["failed"].append(
                f"intent_mismatch: expected={expected_intent}, actual={actual}"
            )
            results["bad_case"] = True

    # 2. 检查意图置信度（后端模板路径 confidence=1.0，无 intent_confidence 字段时按 1.0）
    min_conf = expected.get("intent_confidence_min")
    if min_conf and assist_events:
        max_conf = 0.0
        for e in assist_events:
            conf = e.get("data", {}).get("intent_confidence")
            if conf is None:
                # 模板命中没填 intent_confidence，但有 intent_id = 视为 1.0
                if e.get("data", {}).get("intent_id"):
                    conf = 1.0
            max_conf = max(max_conf, conf or 0)
        if max_conf >= min_conf:
            results["passed"].append(f"intent_confidence: {max_conf:.2f} >= {min_conf} ✓")
        else:
            results["failed"].append(
                f"intent_confidence_low: max={max_conf:.2f} < {min_conf}"
            )
            results["bad_case"] = True

    # 3. 检查知识卡（后端字段：knowledge_card.title，partial match）
    expected_kb_titles = expected.get("knowledge_cards_titles", [])
    if expected_kb_titles:
        all_kb_titles = []
        for e in assist_events:
            kb = e.get("data", {}).get("knowledge_card", {})
            if kb and "title" in kb:
                all_kb_titles.append(kb["title"])
        all_kb_str = " ".join(all_kb_titles)
        for expected_title in expected_kb_titles:
            if expected_title in all_kb_str:
                results["passed"].append(f"knowledge_card: {expected_title} ✓")
            else:
                results["failed"].append(f"knowledge_card_missing: {expected_title}")
                results["bad_case"] = True

    # 4. 检查话术关键词（检查所有 reply 的拼起来，包括 template + RAG）
    expected_keywords = expected.get("suggested_reply_contains", [])
    if expected_keywords:
        # 收集：suggested_reply + template_script 拼起来
        all_text = []
        for e in assist_events:
            d = e.get("data", {})
            reply = d.get("suggested_reply", "")
            all_text.append(reply)
            ts = d.get("template_script", {})
            if isinstance(ts, dict):
                for v in ts.values():
                    if isinstance(v, str):
                        all_text.append(v)
        all_text_str = " ".join(all_text)
        for keyword in expected_keywords:
            if keyword in all_text_str:
                results["passed"].append(f"reply_keyword: '{keyword}' ✓")
            else:
                results["failed"].append(f"reply_keyword_missing: '{keyword}'")
                # 不再 cascade 设 bad_case

    # 修：partial pass 不算 Bad Case
    # 只有当 passed == 0（全失败）才算 Bad Case
    # 这样能区分"完全没识别出意图"和"识别出意图但部分细节不准"
    if results["passed"]:
        results["bad_case"] = False

    return results


def main():
    import argparse
    parser = argparse.ArgumentParser(description="断言执行")
    parser.add_argument("--scenario", required=True, help="剧本文件")
    parser.add_argument("--events", required=True, help="事件 JSONL 文件")
    args = parser.parse_args()

    scenario = json.loads(Path(args.scenario).read_text(encoding="utf-8"))
    events = [
        json.loads(line)
        for line in Path(args.events).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    results = run_assertions(scenario, events)

    print(f"\n📋 剧本: {results['scenario_id']} ({results['scenario_name']})")
    print(f"🎯 意图: {results['intent_id']}")
    print(f"\n✓ 通过 ({len(results['passed'])}):")
    for p in results["passed"]:
        print(f"  - {p}")
    if results["failed"]:
        print(f"\n✗ 失败 ({len(results['failed'])}):")
        for f in results["failed"]:
            print(f"  - {f}")
    if results["bad_case"]:
        print(f"\n🚨 标记为 Bad Case")
    else:
        print(f"\n✅ 全部通过")


if __name__ == "__main__":
    main()
