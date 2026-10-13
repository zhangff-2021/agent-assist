"""
bench_e2e_audio.py - 端到端音频时延基准测试

链路（mock 模式）：
  wav 文件 → /ws/funasr/customer 推 PCM
    → funasr mock final 触发（funasr_mock_delay 模拟 DashScope ASR 推理）
    → /ws/transcript 路径：recommend() → 模板/RAG
    → /ws/assistant 推 ASSISTANT_RECOMMENDATION
    → client 接收

测的是 "音频开始推送" → "看到推荐" 的端到端时延（包含转写）。
"""
from __future__ import annotations
import asyncio
import json
import statistics
import time
import urllib.request
import wave
from pathlib import Path

import websockets

BASE_HTTP = "http://127.0.0.1:8000"
BASE_WS = "ws://127.0.0.1:8000"

CHUNK_MS = 100  # 16kHz 16bit mono 100ms 切片 = 3200 bytes
SAMPLE_RATE = 16000
SAMPLE_WIDTH = 2  # 16bit
CHANNELS = 1
CHUNK_BYTES = SAMPLE_RATE * SAMPLE_WIDTH * CHANNELS * CHUNK_MS // 1000  # 3200


def wav_to_pcm_chunks(wav_path: Path) -> List[bytes]:
    """读 wav → 按 100ms 切片成 PCM chunk 列表"""
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        sw = wf.getsampwidth()
        ch = wf.getnchannels()
        nframes = wf.getnframes()
        raw = wf.readframes(nframes)
    assert (sr, sw, ch) == (SAMPLE_RATE, SAMPLE_WIDTH, CHANNELS), \
        f"wav {wav_path.name} 格式不匹配：{sr}/{sw}/{ch}"
    chunks = [raw[i:i + CHUNK_BYTES] for i in range(0, len(raw), CHUNK_BYTES)]
    return chunks


def list_wav_files() -> List[Path]:
    """列 test-env/audio_cache/scenario_001/ 下 customer 录音（首 5 个 turn）"""
    base = Path(r"D:/minimax-workspace/projects/transfer-20260901/agent-assist/test-env/audio_cache/scenario_001")
    wavs = sorted(base.glob("*_customer.wav"))
    return wavs[:5]  # 取前 5 个测速，避免太长


async def measure_one(wav_path: Path) -> dict:
    """测一条 wav 的端到端时延：funasr 开始 → assistant 收到 ASSISTANT_RECOMMENDATION"""
    sid = f"e2e_audio_{int(time.time()*1000)}"
    # 建 session
    body = json.dumps({
        "call_id": sid,
        "agent_id": 6001,
        "customer_phone": "13900000000",
        "skill_group": "通用",
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{BASE_HTTP}/api/v1/assistant/sessions",
        data=body, method="POST",
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    with urllib.request.urlopen(req) as r:
        assert r.status == 201, f"session create failed: {r.status}"

    # 订阅 assistant
    received_recs: List[Tuple[float, dict]] = []
    received_finals: List[Tuple[float, int]] = []

    async def listen():
        async with websockets.connect(f"{BASE_WS}/ws/assistant?session_id={sid}") as ws:
            try:
                while True:
                    msg = await asyncio.wait_for(ws.recv(), timeout=15.0)
                    data = json.loads(msg)
                    t = time.time()
                    et = data.get("event_type")
                    if et == "ASSISTANT_RECOMMENDATION":
                        received_recs.append((t, data.get("data", {})))
                    elif et == "ASR_TEXT_FINAL":
                        received_finals.append((t, data.get("data", {}).get("seq")))
                    if len(received_recs) >= 1:  # 测一条 final 触发的推荐
                        return
            except asyncio.TimeoutError:
                return

    lt = asyncio.create_task(listen())
    await asyncio.sleep(0.3)

    # 推 wav 到 funasr 端点
    chunks = wav_to_pcm_chunks(wav_path)
    t_audio_start = time.time()
    async with websockets.connect(f"{BASE_WS}/ws/funasr/customer?session_id={sid}") as fws:
        for c in chunks:
            await fws.send(c)
            await asyncio.sleep(0.005)  # 模拟实时推流
        # 推完后等 worker 处理

    try:
        await asyncio.wait_for(lt, timeout=12.0)
    except asyncio.TimeoutError:
        lt.cancel()
        try:
            await lt
        except Exception:
            pass

    if not received_recs:
        return {"wav": wav_path.name, "status": "no_rec", "chunks": len(chunks)}

    t_rec = received_recs[0][0]
    rec = received_recs[0][1]
    audio_to_rec_ms = (t_rec - t_audio_start) * 1000

    # 如果有 final 记录，算 final→rec（替代"转写完成→推荐"）
    final_to_rec_ms = None
    if received_finals:
        t_final = received_finals[0][0]
        final_to_rec_ms = (t_rec - t_final) * 1000

    return {
        "wav": wav_path.name,
        "status": "ok",
        "chunks": len(chunks),
        "audio_duration_ms": len(chunks) * CHUNK_MS,
        "audio_to_rec_ms": round(audio_to_rec_ms, 1),
        "final_to_rec_ms": round(final_to_rec_ms, 1) if final_to_rec_ms else None,
        "intent": rec.get("intent_id"),
        "source": rec.get("source"),
        "server_latency_ms": rec.get("latency_ms"),
    }


async def main():
    wavs = list_wav_files()
    if not wavs:
        print("❌ test-env/audio/ 下没有 wav 文件")
        return
    print(f"找到 {len(wavs)} 个 wav，逐一测端到端时延\n")

    results: List[dict] = []
    for w in wavs:
        try:
            r = await measure_one(w)
        except Exception as e:
            r = {"wav": w.name, "status": "error", "error": str(e)}
        results.append(r)
        if r["status"] == "ok":
            print(
                f"  [ok] {r['wav']:35s} chunks={r['chunks']:3d} "
                f"audio→rec={r['audio_to_rec_ms']:6.0f}ms "
                f"final→rec={r.get('final_to_rec_ms') or 0:6.0f}ms "
                f"server={r['server_latency_ms']:4d}ms "
                f"intent={r['intent']:18s} source={r['source']}"
            )
        else:
            print(f"  [FAIL] {r['wav']:35s} {r.get('status')} {r.get('error', '')}")

    # 统计
    ok = [r for r in results if r["status"] == "ok"]
    if not ok:
        return

    def pct(xs, p):
        xs = sorted(xs)
        if not xs:
            return 0
        k = max(0, min(len(xs) - 1, int(round(p / 100 * (len(xs) - 1)))))
        return xs[k]

    audio_ms = [r["audio_to_rec_ms"] for r in ok]
    final_ms = [r["final_to_rec_ms"] for r in ok if r.get("final_to_rec_ms")]

    print(f"\n=== 端到端时延（{len(ok)} 条 wav）===")
    print(f"\n[音频开始 → 收到推荐]（含转写）")
    print(f"  count: {len(audio_ms)}")
    print(f"  P50: {pct(audio_ms, 50):.0f} ms")
    print(f"  P95: {pct(audio_ms, 95):.0f} ms")
    print(f"  max: {max(audio_ms):.0f} ms")
    print(f"  mean: {statistics.mean(audio_ms):.0f} ms")

    if final_ms:
        print(f"\n[final 转写完成 → 收到推荐]（不含转写）")
        print(f"  count: {len(final_ms)}")
        print(f"  P50: {pct(final_ms, 50):.0f} ms")
        print(f"  P95: {pct(final_ms, 95):.0f} ms")
        print(f"  max: {max(final_ms):.0f} ms")
        print(f"  mean: {statistics.mean(final_ms):.0f} ms")

    # 分类：模板命中 vs RAG
    template = [r for r in ok if r["source"] == "template"]
    rag = [r for r in ok if r["source"] == "rag"]
    print(f"\n[分类]")
    print(f"  模板命中: {len(template)} / {len(ok)}")
    print(f"  RAG 路径: {len(rag)} / {len(ok)}")
    if template:
        t_audio = [r["audio_to_rec_ms"] for r in template]
        print(f"  模板路径 audio→rec P95: {pct(t_audio, 95):.0f} ms")
    if rag:
        r_audio = [r["audio_to_rec_ms"] for r in rag]
        print(f"  RAG 路径  audio→rec P95: {pct(r_audio, 95):.0f} ms")


if __name__ == "__main__":
    asyncio.run(main())
