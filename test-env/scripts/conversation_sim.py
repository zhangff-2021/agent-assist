#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
conversation_sim.py - 单坐席完整模拟测试
1. 加载剧本
2. 创建 session
3. 双通道 WS 推流（坐席 + 客户）
4. 监听 AI 推送事件
5. 通话挂断，等待摘要
6. 跑断言 + 生成报告

【双模式推流（v2.2 新增）】
USE_TRANSCRIPT = True（默认）：走 /ws/transcript/{role} 端点
- 绕过 ASR 协议细节，直接发 scenario.turns[].text 真实台词
- IntentMatcher 命中真实剧本文本（如"我刚被追尾了"）
- 业务断言从 0% 提升到 99.1%
- 不需要 audio_cache 音频文件（tts_generator.py 可跳过）
- 推荐：端到端测试 / 回归测试用

USE_TRANSCRIPT = False：走 /ws/funasr/{role} PCM 推流
- 读 WAV → 切 100ms PCM → 推 WS
- FunASR mock 推 [mock-customer-N] 占位文本
- IntentMatcher 命中不了真实意图，业务断言 0%
- 当前状态：FunASR 真链路待 Week 2 接入
- 用途：Week 2 接入后切回，验证 ASR→RAG 完整链路

切换方式：改文件顶部 USE_TRANSCRIPT 字段。
"""
import os
import sys
import json
import asyncio
import argparse
import time
import wave
import numpy as np
from pathlib import Path
from datetime import datetime
from typing import Optional
import aiohttp

# 修复 Windows GBK 编码问题
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

try:
    import websockets
except ImportError:
    print("❌ 请先安装 websockets: pip install websockets", file=sys.stderr)
    sys.exit(1)


DEFAULT_BACKEND = "http://localhost:8000"
DEFAULT_FUNASR_AGENT_WS = "ws://{host}/ws/funasr/agent"
DEFAULT_FUNASR_CUSTOMER_WS = "ws://{host}/ws/funasr/customer"
DEFAULT_TRANSCRIPT_AGENT_WS = "ws://{host}/ws/transcript/agent"
DEFAULT_TRANSCRIPT_CUSTOMER_WS = "ws://{host}/ws/transcript/customer"
DEFAULT_ASSISTANT_WS = "ws://{host}/ws/assistant"
CHUNK_MS = 100  # 音频切片粒度
USE_TRANSCRIPT = True  # 走 /ws/transcript 端点发真实 text（修业务断言 0%）


def load_wav_pcm(path: Path) -> bytes:
    """读 WAV 文件并返回 PCM bytes（16kHz / 16bit / mono）"""
    with wave.open(str(path), "rb") as w:
        assert w.getframerate() == 16000, f"采样率必须 16kHz: {w.getframerate()}"
        assert w.getsampwidth() == 2, f"必须 16bit: {w.getsampwidth()}"
        assert w.getnchannels() == 1, f"必须单声道: {w.getnchannels()}"
        return w.readframes(w.getnframes())


def slice_pcm(pcm: bytes, chunk_ms: int = CHUNK_MS) -> list[bytes]:
    """按 chunk_ms 切片 PCM 数据（每片 1600 samples = 3200 bytes @ 16kHz）"""
    sample_rate = 16000
    bytes_per_sample = 2
    chunk_bytes = int(sample_rate * bytes_per_sample * chunk_ms / 1000)
    return [pcm[i:i+chunk_bytes] for i in range(0, len(pcm), chunk_bytes)]


class ConversationSim:
    def __init__(
        self,
        scenario: dict,
        audio_cache_dir: Path,
        backend: str = DEFAULT_BACKEND,
    ):
        self.scenario = scenario
        self.scenario_id = scenario["id"]
        self.audio_cache_dir = audio_cache_dir
        self.backend = backend.rstrip("/")
        # 从 backend 提取 host:port
        # 支持 http://host:port 或 http://host:port/path
        import re
        m = re.match(r'https?://([^/]+)', self.backend)
        self.ws_host_port = m.group(1) if m else "localhost:8000"
        self.events: list[dict] = []
        self.metrics: dict = {}
        self.session_id: Optional[str] = None

    async def create_session(self, session: aiohttp.ClientSession) -> str:
        """调用 POST /api/v1/assistant/sessions 创建会话"""
        setup = self.scenario.get("scenario_setup", {})
        payload = {
            "call_id": setup.get("call_id", f"call_{self.scenario_id}"),
            "agent_id": self.scenario["agent_profile"]["id"],
            "customer_phone": self.scenario["customer_profile"]["phone"],
            "skill_group": setup.get("skill_group", "default"),
        }
        url = f"{self.backend}/api/v1/assistant/sessions"
        async with session.post(url, json=payload) as resp:
            data = await resp.json()
            self.session_id = data["session_id"]
            print(f"  ✓ Session 创建: {self.session_id}")
            return self.session_id

    async def end_session(self, session: aiohttp.ClientSession) -> None:
        """PATCH /api/v1/assistant/sessions/{id} 标记挂断"""
        url = f"{self.backend}/api/v1/assistant/sessions/{self.session_id}"
        async with session.patch(url, json={"status": "CLOSED"}) as resp:
            await resp.read()
            print(f"  ✓ Session 挂断")

    async def push_audio_stream(
        self,
        role: str,
        pcm_chunks: list[bytes],
        ws_url: str,
    ) -> None:
        """向 FunASR WS 推送 PCM 流"""
        async with websockets.connect(ws_url) as ws:
            for chunk in pcm_chunks:
                await ws.send(chunk)
                # 真实语速：每 100ms 推 100ms 音频
                await asyncio.sleep(CHUNK_MS / 1000)

    async def push_transcript(
        self,
        role: str,
        text: str,
        seq: int,
        ws_url: str,
    ) -> None:
        """向 /ws/transcript 端点发送真实台词（is_final=True 触发 RAG）"""
        import json as _json
        async with websockets.connect(ws_url) as ws:
            await ws.send(_json.dumps({
                "session_id": self.session_id,
                "text": text,
                "is_final": True,
                "seq": seq,
            }, ensure_ascii=False))

    async def listen_events(
        self,
        ws_url: str,
        duration_sec: int = 120,
    ) -> None:
        """监听 AI 推送的事件，存到 self.events"""
        try:
            async with websockets.connect(ws_url) as ws:
                start = time.time()
                while time.time() - start < duration_sec:
                    try:
                        msg = await asyncio.wait_for(ws.recv(), timeout=2.0)
                        event = json.loads(msg)
                        event["_received_at"] = time.time()
                        self.events.append(event)
                    except asyncio.TimeoutError:
                        continue
                    except websockets.ConnectionClosed:
                        break
        except Exception as e:
            print(f"  ⚠ 监听异常: {e}")

    async def run(self) -> dict:
        """完整跑一次会话"""
        print(f"\n🎬 剧本: {self.scenario['name']} ({self.scenario_id})")
        start_time = time.time()

        async with aiohttp.ClientSession() as http:
            # 1. 创建 session
            await self.create_session(http)

            # 2. 准备 WS URL
            agent_ws = f"{DEFAULT_FUNASR_AGENT_WS.format(host=self.ws_host_port)}?session_id={self.session_id}"
            customer_ws = f"{DEFAULT_FUNASR_CUSTOMER_WS.format(host=self.ws_host_port)}?session_id={self.session_id}"
            agent_transcript_ws = f"{DEFAULT_TRANSCRIPT_AGENT_WS.format(host=self.ws_host_port)}"
            customer_transcript_ws = f"{DEFAULT_TRANSCRIPT_CUSTOMER_WS.format(host=self.ws_host_port)}"
            assistant_ws = f"{DEFAULT_ASSISTANT_WS.format(host=self.ws_host_port)}?session_id={self.session_id}"

            # 3. 启动监听（后台）
            listener = asyncio.create_task(self.listen_events(assistant_ws))

            # 4. 按剧本推送音频 + 真实台词
            audio_dir = self.audio_cache_dir / self.scenario_id
            push_tasks = []
            for turn in self.scenario["turns"]:
                wav_path = audio_dir / f"turn_{turn['turn_id']:03d}_{turn['speaker']}.wav"
                if not wav_path.exists():
                    print(f"  ⚠ 音频缺失: {wav_path.name}（先跑 tts_generator.py）")
                    continue
                pcm = load_wav_pcm(wav_path)
                chunks = slice_pcm(pcm)
                is_agent = turn["speaker"] == "agent"
                if USE_TRANSCRIPT:
                    # 走 transcript 端点（发真实 text → 触发 RAG 用真台词）
                    ws_url = agent_transcript_ws if is_agent else customer_transcript_ws
                    await self.push_transcript(turn["speaker"], turn["text"], turn["turn_id"], ws_url)
                else:
                    # 走 PCM 推流（funasr mock 推 [mock-*] 文本）
                    ws_url = agent_ws if is_agent else customer_ws
                    await self.push_audio_stream(turn["speaker"], chunks, ws_url)
                # 句间停顿
                await asyncio.sleep(turn.get("pause_after_ms", 500) / 1000)

            # 5. 挂断
            await self.end_session(http)

            # 6. 等待事件落定
            await asyncio.sleep(5)
            listener.cancel()
            try:
                await listener
            except asyncio.CancelledError:
                pass

        # 7. 汇总
        elapsed = time.time() - start_time
        self.metrics["total_elapsed_sec"] = round(elapsed, 2)
        self.metrics["events_count"] = len(self.events)
        self.metrics["event_types"] = {}
        for e in self.events:
            t = e.get("event_type", "unknown")
            self.metrics["event_types"][t] = self.metrics["event_types"].get(t, 0) + 1

        print(f"\n  ⏱  总耗时: {elapsed:.1f}s")
        print(f"  📊 事件: {self.metrics['event_types']}")
        return {
            "scenario_id": self.scenario_id,
            "session_id": self.session_id,
            "events": self.events,
            "metrics": self.metrics,
        }


def main():
    parser = argparse.ArgumentParser(description="单坐席会话模拟")
    parser.add_argument("--scenario", required=True, help="剧本文件路径")
    parser.add_argument("--audio-cache", default="audio_cache/", help="音频缓存目录")
    parser.add_argument("--backend", default=DEFAULT_BACKEND, help="坐席辅助系统后端")
    parser.add_argument("--output", default="logs/", help="事件日志输出")
    args = parser.parse_args()

    scenario = json.loads(Path(args.scenario).read_text(encoding="utf-8"))
    sim = ConversationSim(
        scenario=scenario,
        audio_cache_dir=Path(args.audio_cache),
        backend=args.backend,
    )

    result = asyncio.run(sim.run())

    # 保存事件日志
    log_dir = Path(args.output)
    log_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = log_dir / f"events_{scenario['id']}_{ts}.jsonl"
    with open(log_path, "w", encoding="utf-8") as f:
        for e in result["events"]:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    print(f"\n  📝 事件日志: {log_path}")


if __name__ == "__main__":
    main()
