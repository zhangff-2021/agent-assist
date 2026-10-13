#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
mock_backend.py - 模拟坐席辅助系统后端
- REST: POST /api/v1/assistant/sessions
- WS: /ws/funasr/agent, /ws/funasr/customer (接收 PCM 推流)
- WS: /ws/assistant (推送 AI 事件)

用于：没有真实坐席辅助系统时验证模拟器推流协议
"""
import asyncio
import json
import time
import argparse
import wave
from pathlib import Path
from aiohttp import web, WSMsgType
import numpy as np


# 内存中保存的 session 状态
SESSIONS: dict = {}
# 收到 PCM 数据的统计
AUDIO_RECV: dict = {}


async def create_session(request):
    """POST /api/v1/assistant/sessions"""
    body = await request.json()
    call_id = body.get("call_id", f"call_{int(time.time())}")
    session_id = call_id  # 简化：用 call_id 当 session_id
    SESSIONS[session_id] = {
        "status": "ACTIVE",
        "agent_id": body.get("agent_id"),
        "customer_phone": body.get("customer_phone"),
        "skill_group": body.get("skill_group"),
        "start_time": time.time(),
    }
    AUDIO_RECV[session_id] = {"agent": 0, "customer": 0}
    return web.json_response({
        "session_id": session_id,
        "status": "ACTIVE",
        "start_time": SESSIONS[session_id]["start_time"],
    })


async def patch_session(request):
    """PATCH /api/v1/assistant/sessions/{id}"""
    session_id = request.match_info["session_id"]
    body = await request.json()
    if session_id in SESSIONS:
        SESSIONS[session_id].update(body)
        SESSIONS[session_id]["end_time"] = time.time()
    return web.json_response({"status": "ok"})


async def funasr_ws(request):
    """WS /ws/funasr/{role}?session_id=... 接收 PCM 推流"""
    role = request.match_info["role"]  # agent / customer
    session_id = request.query.get("session_id", "unknown")
    ws = web.WebSocketResponse(max_msg_size=10 * 1024 * 1024)
    await ws.prepare(request)

    chunk_count = 0
    total_bytes = 0
    print(f"  [funasr/{role}] WS connected, session={session_id}")
    try:
        async for msg in ws:
            if msg.type == WSMsgType.BINARY:
                chunk_count += 1
                total_bytes += len(msg.data)
                # 每 5 个 chunk 模拟推送一次 ASR_TEXT_UPDATE
                if chunk_count % 5 == 0:
                    print(f"  [funasr/{role}] recv {chunk_count} chunks, {total_bytes} bytes")
            elif msg.type == WSMsgType.ERROR:
                print(f"  [funasr/{role}] ws error")
    except Exception as e:
        print(f"  [funasr/{role}] ws exception: {e}")
    finally:
        if session_id in AUDIO_RECV:
            AUDIO_RECV[session_id][role] = total_bytes
        print(f"  [funasr/{role}] WS closed, total={total_bytes} bytes")
    return ws


async def assistant_ws(request):
    """WS /ws/assistant?session_id=... 模拟推送 AI 事件"""
    session_id = request.query.get("session_id", "unknown")
    ws = web.WebSocketResponse()
    await ws.prepare(request)
    print(f"  [assistant] WS connected, session={session_id}")

    try:
        # 主动推送几个事件
        for i in range(3):
            await asyncio.sleep(0.5)
            event = {
                "event_type": "AI_ASSIST_UPDATE",
                "session_id": session_id,
                "timestamp": int(time.time() * 1000),
                "data": {
                    "intent": "car_accident" if i == 0 else "car_accident_followup",
                    "intent_confidence": 0.92,
                    "knowledge": {
                        "title": "车险第一现场报案标准SOP",
                        "summary": "请引导客户保持冷静，不要挪动车辆...",
                        "source_url": "/kb/article/1001",
                        "score": 0.88,
                    },
                    "suggested_reply": "您好，请先保持冷静，请问您和车上人员有没有受伤？",
                    "suggested_reply_confidence": 0.78,
                },
            }
            await ws.send_json(event)
            print(f"  [assistant] sent event #{i+1}")

        # 推送 SESSION_ENDED
        await asyncio.sleep(0.5)
        await ws.send_json({
            "event_type": "SESSION_ENDED",
            "session_id": session_id,
            "timestamp": int(time.time() * 1000),
            "data": {"end_time": time.time()},
        })
        print(f"  [assistant] sent SESSION_ENDED")

        # 保持连接一段时间
        await asyncio.sleep(2)
    except Exception as e:
        print(f"  [assistant] ws exception: {e}")
    finally:
        print(f"  [assistant] WS closed")
    return ws


async def health(request):
    return web.json_response({"status": "ok", "sessions": len(SESSIONS)})


async def stats(request):
    return web.json_response({
        "sessions": SESSIONS,
        "audio_recv": AUDIO_RECV,
    })


def create_app():
    app = web.Application()
    app.router.add_post("/api/v1/assistant/sessions", create_session)
    app.router.add_patch("/api/v1/assistant/sessions/{session_id}", patch_session)
    app.router.add_get("/ws/funasr/{role}", funasr_ws)
    app.router.add_get("/ws/assistant", assistant_ws)
    app.router.add_get("/health", health)
    app.router.add_get("/stats", stats)
    return app


def main():
    parser = argparse.ArgumentParser(description="Mock 坐席辅助系统后端")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址")
    parser.add_argument("--port", type=int, default=8765, help="监听端口")
    args = parser.parse_args()

    print(f"Mock backend: http://{args.host}:{args.port}")
    print(f"  POST  /api/v1/assistant/sessions")
    print(f"  PATCH /api/v1/assistant/sessions/{{id}}")
    print(f"  WS    /ws/funasr/{{role}}?session_id=...")
    print(f"  WS    /ws/assistant?session_id=...")
    print(f"  GET   /health")
    print(f"  GET   /stats")
    web.run_app(create_app(), host=args.host, port=args.port, print=lambda *a: None)


if __name__ == "__main__":
    main()
