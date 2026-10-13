"""
bench_rag_latency.py - RAG 链路时延基准测试

跑 N 轮"无模板命中"的 final 转写，统计：
- client_perceived_latency_ms：transcript 发出 → ASSISTANT_RECOMMENDATION 到达
  （= queue 等待 + retrieve + generate + 推 WS，全链路）
- server_latency_ms：worker 内部 retrieve+generate 耗时（来自 data.latency_ms 字段）

mock 模式只是看下限；真实百炼预期时延见 README。
"""
from __future__ import annotations
import asyncio
import json
import statistics
import time
import urllib.request

import websockets

BASE_HTTP = "http://127.0.0.1:8000"
BASE_WS = "ws://127.0.0.1:8000"

# 12 轮"无模板命中"的话术（再次避坑："理赔/免赔额" 也在模板里）
QUERIES = [
    "请问贵司的偿付能力充足率是多少？",
    "我想了解一下保险公司的资金运用范围",
    "贵公司的再保险合作方有哪些？",
    "电子保单和纸质保单的法律效力一样吗？",
    "保险标的转让需要通知保险公司吗？",
    "代位求偿权是什么意思？",
    "保险合同的成立与生效有什么区别？",
    "贵司的客服热线工作时间是怎样的？",
    "保险欺诈有哪些常见的识别要点？",
    "贵司对未成年被保险人的保额有限制吗？",
    "境外旅行时保单是否自动生效？",
    "贵司对不同地区的保单费率有差异吗？",
]


async def main(n_rounds: int = 1):
    # 1) 建 session
    sid = f"bench_{int(time.time())}"
    body = json.dumps({
        "call_id": sid,
        "agent_id": 9999,
        "customer_phone": "13900000000",
        "skill_group": "寿险",
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{BASE_HTTP}/api/v1/assistant/sessions",
        data=body, method="POST",
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    with urllib.request.urlopen(req) as r:
        print(f"[setup] session created: {r.status}")

    # 2) 订阅 assistant WS（按 seq 记录 recv 时间）
    client_latencies: List[float] = []
    server_latencies: List[int] = []
    sources: List[str] = []

    async def listen_and_record():
        async with websockets.connect(f"{BASE_WS}/ws/assistant?session_id={sid}") as ws:
            try:
                while True:
                    msg = await asyncio.wait_for(ws.recv(), timeout=30.0)
                    data = json.loads(msg)
                    et = data.get("event_type")
                    if et != "ASSISTANT_RECOMMENDATION":
                        continue
                    d = data.get("data", {})
                    src = d.get("source", "?")
                    sources.append(src)
                    server_ms = d.get("latency_ms")
                    if server_ms is not None:
                        server_latencies.append(int(server_ms))
                    client_latencies.append(time.time() * 1000)
                    if len(sources) >= n_rounds:
                        return
            except asyncio.TimeoutError:
                return

    listen_task = asyncio.create_task(listen_and_record())
    await asyncio.sleep(0.3)

    # 3) 推 N 条 final 转写（记 send_time）
    send_times: List[float] = []
    async with websockets.connect(f"{BASE_WS}/ws/transcript/customer") as ts:
        for i, q in enumerate(QUERIES[:n_rounds], 1):
            await ts.send(json.dumps({
                "session_id": sid,
                "text": q,
                "is_final": True,
                "seq": i,
            }, ensure_ascii=False))
            send_times.append(time.time() * 1000)
            await asyncio.sleep(0.2)  # 间隔避免挤

    # 4) 等 worker 处理完
    try:
        await asyncio.wait_for(listen_task, timeout=40.0)
    except asyncio.TimeoutError:
        listen_task.cancel()
        try:
            await listen_task
        except Exception:
            pass

    # 5) 算客户端感知时延：recv_time[i] - send_time[i]（按到达顺序配对）
    # 注意：因为 worker 串行处理，第 i 条 send 对应 worker 处理后到达的 recv
    # 简化：list zip 起来按到达时间差计算
    n = min(len(client_latencies), len(send_times))
    client_latencies = [client_latencies[i] - send_times[i] for i in range(n)]

    # 5) 统计
    print(f"\n=== RAG 链路时延（{len(sources)} 轮）===")
    print(f"source 分布: {dict((s, sources.count(s)) for s in set(sources))}")
    if not client_latencies:
        print("⚠️ 没有收到 ASSISTANT_RECOMMENDATION")
        return

    def pct(xs, p):
        xs = sorted(xs)
        if not xs:
            return 0
        k = max(0, min(len(xs) - 1, int(round(p / 100 * (len(xs) - 1)))))
        return xs[k]

    print(f"\n[客户端感知] transcript 发出 → WS 收到 ASSISTANT_RECOMMENDATION")
    print(f"  count : {len(client_latencies)}")
    print(f"  P50   : {pct(client_latencies, 50):.1f} ms")
    print(f"  P95   : {pct(client_latencies, 95):.1f} ms")
    print(f"  max   : {max(client_latencies):.1f} ms")
    print(f"  mean  : {statistics.mean(client_latencies):.1f} ms")

    if server_latencies:
        print(f"\n[服务端] worker 内部 retrieve + generate 耗时（来自 data.latency_ms）")
        print(f"  count : {len(server_latencies)}")
        print(f"  P50   : {pct(server_latencies, 50)} ms")
        print(f"  P95   : {pct(server_latencies, 95)} ms")
        print(f"  max   : {max(server_latencies)} ms")
        print(f"  mean  : {statistics.mean(server_latencies):.1f} ms")


if __name__ == "__main__":
    import sys
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    asyncio.run(main(n))
