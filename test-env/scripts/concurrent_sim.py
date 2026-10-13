#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
concurrent_sim.py - 多坐席并发压测
启动 N 个 worker 并行跑不同剧本，统计性能指标

【依赖 transcript 端点（v2.2）】
依赖 conversation_sim.USE_TRANSCRIPT = True（默认）：
- 多进程 worker 走 transcript 端点发真实 text
- IntentMatcher 命中真实意图，30 剧本 30/30 pass
- 当前最佳：30/30 success，29.9s，P50 9.21s

【进程模式】
- 多进程（默认）：每个 worker 一个进程，CPU 隔离
- Windows 注意：用 'spawn'（Python 3.13 默认），worker 函数必须在模块顶层可导入
- 推荐 Python 3.10+，避免 multiprocessing spawn/forkserver 问题
"""
import os
import sys
import json
import argparse
import time
import statistics
import asyncio
import multiprocessing as mp
from pathlib import Path
from datetime import datetime
from typing import Optional

# 修复 Windows GBK 编码问题
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# 复用 conversation_sim
sys.path.insert(0, str(Path(__file__).parent))
from conversation_sim import ConversationSim, DEFAULT_BACKEND


def run_one_scenario(args_tuple):
    """单剧本执行（worker 进程入口）"""
    scenario_path, audio_cache, backend, output_dir = args_tuple
    scenario = json.loads(Path(scenario_path).read_text(encoding="utf-8"))
    sim = ConversationSim(
        scenario=scenario,
        audio_cache_dir=Path(audio_cache),
        backend=backend,
    )
    try:
        result = asyncio.run(sim.run())
        # 保存事件
        log_dir = Path(output_dir)
        log_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        log_path = log_dir / f"events_{scenario['id']}_{ts}.jsonl"
        with open(log_path, "w", encoding="utf-8") as f:
            for e in result["events"]:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")
        return {
            "scenario_id": scenario["id"],
            "session_id": result["session_id"],
            "events_count": len(result["events"]),
            "elapsed_sec": result["metrics"]["total_elapsed_sec"],
            "status": "success",
        }
    except Exception as e:
        return {
            "scenario_id": scenario["id"],
            "status": "error",
            "error": str(e),
        }


def collect_scenarios(scenarios_dir: Path, mode: str = "stress", rounds: int = 1) -> list:
    """收集剧本（stress 模式循环分配；regression 模式按 rounds 倍数）"""
    scenarios = sorted(scenarios_dir.glob("*.json"))
    if not scenarios:
        return []
    if mode == "regression":
        # 每个剧本跑 rounds 轮
        return scenarios * rounds
    # stress 模式：每个剧本跑 1 次
    return scenarios


def main():
    parser = argparse.ArgumentParser(description="多坐席并发压测")
    parser.add_argument("--scenarios", default="scenarios/", help="剧本目录")
    parser.add_argument("--audio-cache", default="audio_cache/", help="音频缓存")
    parser.add_argument("--backend", default=DEFAULT_BACKEND, help="后端地址")
    parser.add_argument("--concurrency", type=int, default=10, help="并发坐席数（最高 10）")
    parser.add_argument("--rounds", type=int, default=1, help="每个剧本跑几轮（regression 模式）")
    parser.add_argument("--mode", choices=["stress", "regression"], default="stress", help="测试模式")
    parser.add_argument("--output", default="logs/", help="事件日志输出")
    args = parser.parse_args()

    if args.concurrency > 10:
        print(f"⚠ 并发数 {args.concurrency} 超过推荐上限 10，强制限制为 10")
        args.concurrency = 10

    scenarios_dir = Path(args.scenarios)
    scenarios = collect_scenarios(scenarios_dir, args.mode, args.rounds)
    if not scenarios:
        print(f"❌ 未找到剧本: {scenarios_dir}", file=sys.stderr)
        sys.exit(1)

    print(f"\n🚀 并发模式: {args.mode}")
    print(f"📋 剧本数: {len(scenarios)}")
    print(f"👥 并发数: {args.concurrency}")
    print(f"🎯 后端: {args.backend}")
    print(f"⏰ 开始时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    start = time.time()
    tasks = [
        (str(p), args.audio_cache, args.backend, args.output)
        for p in scenarios
    ]

    # 用进程池限制并发
    results = []
    with mp.Pool(processes=args.concurrency) as pool:
        for i, result in enumerate(pool.imap_unordered(run_one_scenario, tasks), 1):
            results.append(result)
            status = "✓" if result["status"] == "success" else "✗"
            elapsed = result.get("elapsed_sec", "n/a")
            print(f"  [{i}/{len(tasks)}] {status} {result['scenario_id']} ({elapsed}s)")

    total = time.time() - start
    successes = [r for r in results if r["status"] == "success"]
    errors = [r for r in results if r["status"] == "error"]

    # 统计
    elapsed_list = [r["elapsed_sec"] for r in successes if "elapsed_sec" in r]
    p50 = statistics.median(elapsed_list) if elapsed_list else 0
    p95 = (
        sorted(elapsed_list)[int(len(elapsed_list) * 0.95)]
        if len(elapsed_list) > 1
        else (elapsed_list[0] if elapsed_list else 0)
    )
    p99 = (
        sorted(elapsed_list)[int(len(elapsed_list) * 0.99)]
        if len(elapsed_list) > 1
        else (elapsed_list[0] if elapsed_list else 0)
    )

    print(f"\n{'='*50}")
    print(f"✅ 成功: {len(successes)}/{len(results)}")
    print(f"❌ 失败: {len(errors)}")
    if errors:
        for e in errors[:3]:
            print(f"   - {e['scenario_id']}: {e.get('error', '')[:80]}")
    print(f"⏱  总耗时: {total:.1f}s")
    print(f"📊 延迟统计（仅成功）:")
    print(f"   P50: {p50:.2f}s")
    print(f"   P95: {p95:.2f}s")
    print(f"   P99: {p99:.2f}s")

    # 保存汇总报告
    report_dir = Path("reports/")
    report_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = report_dir / f"stress_{ts}.md"
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(f"# 并发压测报告 {ts}\n\n")
        f.write(f"- 模式: {args.mode}\n")
        f.write(f"- 并发: {args.concurrency}\n")
        f.write(f"- 剧本数: {len(scenarios)}\n")
        f.write(f"- 总耗时: {total:.1f}s\n")
        f.write(f"- 成功: {len(successes)}\n")
        f.write(f"- 失败: {len(errors)}\n\n")
        f.write(f"## 延迟\n\n")
        f.write(f"- P50: {p50:.2f}s\n")
        f.write(f"- P95: {p95:.2f}s\n")
        f.write(f"- P99: {p99:.2f}s\n\n")
        if errors:
            f.write(f"## 失败明细\n\n")
            for e in errors:
                f.write(f"- {e['scenario_id']}: {e.get('error', '')}\n")
    print(f"\n📄 报告: {report_path}")


if __name__ == "__main__":
    main()
