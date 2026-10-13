#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tts_generator.py - 把剧本中的客户/坐席对话预先生成 WAV 文件
使用阿里云百炼 CosyVoice HTTP 非实时合成接口
"""
import os
import sys
import json
import argparse
import time
from pathlib import Path
from typing import Optional

# 修复 Windows GBK 编码问题
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

try:
    from dashscope.audio.http_tts.http_speech_synthesizer import (
        HttpSpeechSynthesizer,
        AudioFormat,
    )
except ImportError:
    print("❌ 请先安装 dashscope: pip install dashscope", file=sys.stderr)
    sys.exit(1)


def get_api_key() -> Optional[str]:
    """从环境变量读 API Key，不硬编码"""
    key = os.environ.get("DASHSCOPE_API_KEY")
    if not key:
        print("❌ 环境变量 DASHSCOPE_API_KEY 未设置", file=sys.stderr)
        print("   export DASHSCOPE_API_KEY='sk-xxx'", file=sys.stderr)
        sys.exit(1)
    return key


def synthesize_one(
    text: str,
    voice: str,
    output_path: Path,
    model: str = "cosyvoice-v3-flash",
    sample_rate: int = 16000,
    speech_rate: float = 1.0,
) -> bool:
    """合成一条文本到 WAV 文件"""
    if output_path.exists():
        print(f"  ⏭ 已存在: {output_path.name}")
        return True

    try:
        # 调用阿里云 TTS
        result = HttpSpeechSynthesizer.call(
            model=model,
            text=text,
            voice=voice,
            format=AudioFormat.WAV_16000HZ_MONO_16BIT,
            sample_rate=sample_rate,
            stream=False,
        )

        # 下载音频（CosyVoice 返回 URL）
        import urllib.request
        urllib.request.urlretrieve(result.audio_url, str(output_path))
        size_kb = output_path.stat().st_size / 1024
        print(f"  ✓ {output_path.name} ({size_kb:.1f} KB)")
        return True
    except Exception as e:
        print(f"  ✗ 失败: {text[:30]}... → {e}", file=sys.stderr)
        return False


def process_scenario(
    scenario_path: Path,
    output_dir: Path,
    skip_existing: bool = True,
) -> dict:
    """处理一个剧本，生成所有音频"""
    print(f"\n📋 剧本: {scenario_path.name}")
    scenario = json.loads(scenario_path.read_text(encoding="utf-8"))
    scenario_id = scenario["id"]

    tts_cfg = scenario.get("tts_config", {})
    model = tts_cfg.get("model", "cosyvoice-v3-flash")
    sample_rate = tts_cfg.get("sample_rate", 16000)

    # 角色音色映射
    voices = {
        "customer": scenario["customer_profile"].get("voice", "longanyang"),
        "agent": scenario["agent_profile"].get("voice", "longxiaochun"),
    }
    speech_rates = {
        "customer": scenario["customer_profile"].get("speech_rate", 1.0),
        "agent": scenario["agent_profile"].get("speech_rate", 1.0),
    }

    # 输出目录
    out_dir = output_dir / scenario_id
    out_dir.mkdir(parents=True, exist_ok=True)

    success = 0
    total = len(scenario["turns"])

    for turn in scenario["turns"]:
        speaker = turn["speaker"]
        voice = voices.get(speaker, "longanyang")
        rate = speech_rates.get(speaker, 1.0)

        out_path = out_dir / f"turn_{turn['turn_id']:03d}_{speaker}.wav"
        if skip_existing and out_path.exists():
            print(f"  ⏭ {out_path.name} (跳过)")
            success += 1
            continue

        ok = synthesize_one(
            text=turn["text"],
            voice=voice,
            output_path=out_path,
            model=model,
            sample_rate=sample_rate,
            speech_rate=rate,
        )
        if ok:
            success += 1
        # 避免打满 API 限流
        time.sleep(0.3)

    print(f"  完成: {success}/{total}")
    return {"scenario_id": scenario_id, "success": success, "total": total}


def main():
    parser = argparse.ArgumentParser(description="剧本音频预生成")
    parser.add_argument("--scenarios", default="scenarios/", help="剧本目录")
    parser.add_argument("--output", default="audio_cache/", help="音频输出目录")
    parser.add_argument("--force", action="store_true", help="强制重新生成（覆盖）")
    args = parser.parse_args()

    api_key = get_api_key()

    # 加载所有剧本
    scenario_dir = Path(args.scenarios)
    scenarios = sorted(scenario_dir.glob("*.json"))
    if not scenarios:
        print(f"❌ 未找到剧本: {scenario_dir}", file=sys.stderr)
        sys.exit(1)

    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"📦 共 {len(scenarios)} 个剧本")
    print(f"💾 输出: {output_dir.absolute()}")
    print(f"🔑 API Key 已设置: {api_key[:8]}...")

    start = time.time()
    results = []
    for scenario_path in scenarios:
        result = process_scenario(scenario_path, output_dir, skip_existing=not args.force)
        results.append(result)

    elapsed = time.time() - start
    total_success = sum(r["success"] for r in results)
    total_count = sum(r["total"] for r in results)

    print(f"\n{'='*50}")
    print(f"✅ 完成: {total_success}/{total_count} 条音频")
    print(f"⏱  耗时: {elapsed:.1f}s")
    print(f"📁 缓存: {output_dir.absolute()}")


if __name__ == "__main__":
    main()
