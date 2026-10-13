#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
report_generator.py - 测试报告生成器
汇总所有事件日志 + 跑断言 + 输出 Markdown 报告
"""
import json
import argparse
import sys
from pathlib import Path
from datetime import datetime
from collections import defaultdict

from assertion_runner import run_assertions

# 修复 Windows GBK 编码问题
sys.stdout.reconfigure(encoding='utf-8', errors='replace')


def collect_event_logs(log_dir: Path) -> list[dict]:
    """收集所有事件日志
    文件名格式：events_scenario_001_20260827_092539.jsonl
    scenario_id 从文件名提取：scenario_001
    """
    logs = []
    for log_file in sorted(log_dir.glob("events_*.jsonl")):
        events = [
            json.loads(line)
            for line in log_file.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        # 解析 scenario_id：events_scenario_001_xxx.jsonl
        # → parts = ['events', 'scenario', '001', '20260827', '092539']
        # → 找连续的 scenario_NNN 部分
        parts = log_file.stem.split("_")
        scenario_id = "unknown"
        # 找形如 scenario + 数字 的组合
        for i in range(len(parts) - 1):
            if parts[i] == "scenario" and i + 1 < len(parts):
                scenario_id = f"scenario_{parts[i+1]}"
                break
        logs.append({
            "log_file": str(log_file),
            "scenario_id_from_log": scenario_id,
            "events": events,
        })
    return logs


def find_scenario(scenarios_dir: Path, scenario_id: str):
    """根据 ID 找剧本文件"""
    for p in scenarios_dir.glob("*.json"):
        try:
            s = json.loads(p.read_text(encoding="utf-8"))
            if s.get("id") == scenario_id:
                return s, p
        except Exception:
            continue
    return None, None


def generate_report(
    scenarios_dir: Path,
    log_dir: Path,
    output_path: Path,
):
    """生成汇总报告"""
    logs = collect_event_logs(log_dir)
    if not logs:
        print(f"⚠ 日志目录无事件文件: {log_dir}")
        return

    all_results = []
    bad_cases = []

    for log in logs:
        scenario_id = log["scenario_id_from_log"]
        scenario, _ = find_scenario(scenarios_dir, scenario_id)
        if not scenario:
            continue
        result = run_assertions(scenario, log["events"])
        all_results.append(result)
        if result["bad_case"]:
            bad_cases.append(result)

    # 统计
    total = len(all_results)
    passed = total - len(bad_cases)
    pass_rate = passed / total * 100 if total > 0 else 0

    # 写报告
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(f"# 测试汇总报告\n\n")
        f.write(f"**生成时间**：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
        f.write(f"**总剧本数**：{total}\n")
        f.write(f"**通过**：{passed}\n")
        f.write(f"**失败（Bad Case）**：{len(bad_cases)}\n")
        f.write(f"**通过率**：{pass_rate:.1f}%\n\n")

        f.write(f"## 明细\n\n")
        f.write(f"| 剧本 | 意图 | 通过项 | 失败项 | 状态 |\n")
        f.write(f"|---|---|---|---|---|\n")
        for r in all_results:
            status = "✅" if not r["bad_case"] else "❌"
            f.write(f"| {r['scenario_id']} {r['scenario_name']} | {r['intent_id']} | "
                    f"{len(r['passed'])} | {len(r['failed'])} | {status} |\n")

        if bad_cases:
            f.write(f"\n## Bad Case 详情\n\n")
            for r in bad_cases:
                f.write(f"### {r['scenario_id']} - {r['scenario_name']}\n\n")
                f.write(f"**意图**：{r['intent_id']}\n\n")
                f.write(f"**失败项**：\n")
                for fail in r["failed"]:
                    f.write(f"- {fail}\n")
                f.write(f"\n")

    print(f"\n📄 报告: {output_path}")
    print(f"   通过率: {pass_rate:.1f}% ({passed}/{total})")
    if bad_cases:
        print(f"   Bad Case: {len(bad_cases)} 个")


def main():
    parser = argparse.ArgumentParser(description="报告生成")
    parser.add_argument("--scenarios", default="scenarios/", help="剧本目录")
    parser.add_argument("--input", default="logs/", help="事件日志目录")
    parser.add_argument("--output", default="reports/summary.md", help="报告输出")
    args = parser.parse_args()

    generate_report(
        scenarios_dir=Path(args.scenarios),
        log_dir=Path(args.input),
        output_path=Path(args.output),
    )


if __name__ == "__main__":
    main()
