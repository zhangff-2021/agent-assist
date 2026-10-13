#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
mock_tts.py - 不调真实 TTS，用 numpy 正弦波生成测试音频
用于：没有 DASHSCOPE_API_KEY 时也能跑通端到端测试
"""
import json
import argparse
import wave
import math
import struct
import numpy as np
from pathlib import Path


def synthesize_mock(
    text: str,
    output_path: Path,
    sample_rate: int = 16000,
    duration_per_char_ms: float = 80.0,  # 约 12.5 字/秒
    base_freq: float = 200.0,            # 基频
):
    """用正弦波合成音频（不真实，但能跑通 FunASR 测试）"""
    n_samples = int(sample_rate * len(text) * duration_per_char_ms / 1000)
    if n_samples == 0:
        n_samples = sample_rate  # 至少 1s

    t = np.linspace(0, n_samples / sample_rate, n_samples, endpoint=False)
    # 用 200Hz 模拟男声
    audio = 0.3 * np.sin(2 * math.pi * base_freq * t)
    # 加上一些谐波让声音不那么"干净"
    audio += 0.15 * np.sin(2 * math.pi * base_freq * 2 * t)
    audio += 0.05 * np.sin(2 * math.pi * base_freq * 3 * t)
    # 16bit PCM
    audio_int16 = (audio * 32767).astype(np.int16)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output_path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(audio_int16.tobytes())


def process_scenario(scenario_path: Path, output_dir: Path) -> dict:
    # 用 utf-8-sig 兼容 PowerShell 写出的 BOM
    raw = scenario_path.read_bytes()
    scenario = json.loads(raw.decode("utf-8-sig"))
    scenario_id = scenario["id"]

    voices = {
        "customer": scenario["customer_profile"].get("voice", "longanyang"),
        "agent": scenario["agent_profile"].get("voice", "longxiaochun"),
    }
    # 不同音色不同基频
    base_freqs = {
        "longanyang": 180.0,   # 男声低沉
        "longxiaocheng": 280.0,  # 女声
        "longanyue": 260.0,
        "longxiaochun": 240.0,
    }

    out_dir = output_dir / scenario_id
    out_dir.mkdir(parents=True, exist_ok=True)

    success = 0
    for turn in scenario["turns"]:
        out_path = out_dir / f"turn_{turn['turn_id']:03d}_{turn['speaker']}.wav"
        if out_path.exists():
            print(f"  skip {out_path.name}")
            success += 1
            continue
        voice = voices.get(turn["speaker"], "longanyang")
        freq = base_freqs.get(voice, 200.0)
        synthesize_mock(
            text=turn["text"],
            output_path=out_path,
            base_freq=freq,
        )
        size_kb = out_path.stat().st_size / 1024
        print(f"  OK {out_path.name} ({size_kb:.1f} KB, freq={freq}Hz)")
        success += 1
    return {"scenario_id": scenario_id, "success": success, "total": len(scenario["turns"])}


def main():
    parser = argparse.ArgumentParser(description="Mock TTS（不调真实 API）")
    parser.add_argument("--scenarios", default="scenarios/", help="剧本目录")
    parser.add_argument("--output", default="audio_cache/", help="音频输出")
    args = parser.parse_args()

    scenarios = sorted(Path(args.scenarios).glob("*.json"))
    if not scenarios:
        print(f"no scenarios in {args.scenarios}")
        return

    print(f"Mock TTS: generating test audio for {len(scenarios)} scenarios")
    print("(使用正弦波，不调真实 TTS API，仅用于环境联调)")
    print("=" * 50)

    output_dir = Path(args.output)
    for s in scenarios:
        print(f"\nscenario: {s.name}")
        process_scenario(s, output_dir)


if __name__ == "__main__":
    main()
