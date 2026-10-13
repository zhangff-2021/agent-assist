"""
funasr_client.py - 阿里云 FunASR 客户端（双通道）
对应 v2.1 设计文档 §2.1 语音与感知层
- 坐席流：1 个 WS 连接
- 客户流：1 个 WS 连接
- 同 session_id 关联
- 流式输出转写文本（带 role 标记）
"""
from __future__ import annotations
import asyncio
import json
import logging
import uuid
from typing import AsyncIterator, Callable, Awaitable, Optional, List, Dict, Set, Tuple
import websockets

from app.core.config import settings

logger = logging.getLogger(__name__)


class FunASRChannel:
    """FunASR 单通道客户端（坐席 或 客户）"""
    def __init__(
        self,
        session_id: str,
        role: str,  # "agent" / "customer"
        api_key: Optional[str] = None,
        ws_url: Optional[str] = None,
        model: Optional[str] = None,
    ) -> None:
        self.session_id = session_id
        self.role = role
        self.api_key = api_key or settings.funasr_api_key or settings.dashscope_api_key
        self.ws_url = ws_url or (
            settings.funasr_agent_ws_url if role == "agent" else settings.funasr_customer_ws_url
        )
        self.model = model or settings.funasr_model
        self._ws: Optional[websockets.WebSocketClientProtocol] = None
        self._task_id: str = str(uuid.uuid4())
        self._running = False

    async def connect(self) -> None:
        """连接 FunASR 并发送开始消息"""
        if not self.api_key:
            raise ValueError(f"FunASR API key not set for {self.role} channel")

        logger.info(f"[funasr/{self.role}] connecting to {self.ws_url[:50]}...")
        self._ws = await websockets.connect(
            self.ws_url,
            additional_headers={"Authorization": f"Bearer {self.api_key}"},
        )
        # 发送开始识别指令（阿里云智能语音交互协议）
        start_msg = {
            "header": {
                "action": "run",
                "task_id": self._task_id,
                "streaming": "duplex",
                "incremental": True,
            },
            "payload": {
                "model": self.model,
                "parameters": {
                    "format": "pcm",
                    "sample_rate": 16000,
                    "enable_words": True,
                    "punctuation": False,
                    "口语润色": True,
                },
                "input": {},
            },
        }
        await self._ws.send(json.dumps(start_msg))
        self._running = True
        logger.info(f"[funasr/{self.role}] connected, task_id={self._task_id}")

    async def send_audio(self, pcm: bytes) -> None:
        """发送 PCM 数据（16kHz / 16bit / mono，100ms 切片）"""
        if not self._running or self._ws is None:
            raise RuntimeError(f"FunASR {self.role} not connected")
        await self._ws.send(pcm)

    async def receive_text(
        self, on_partial: Optional[Callable[[str, dict], Awaitable[None]]] = None
    ) -> AsyncIterator[dict]:
        """异步迭代转写结果
        yield: {
            "text": str,
            "is_final": bool,
            "begin_time": int (ms),
            "end_time": int (ms),
        }
        """
        if not self._running or self._ws is None:
            raise RuntimeError(f"FunASR {self.role} not connected")
        async for raw in self._ws:
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                logger.warning(f"[funasr/{self.role}] non-json message: {raw[:100]}")
                continue
            event = msg.get("header", {}).get("event")
            payload = msg.get("payload", {})
            if event == "result" or event == "asr_result":
                # 完整结果
                text = payload.get("text", "")
                yield {
                    "text": text,
                    "is_final": True,
                    "begin_time": payload.get("begin_time", 0),
                    "end_time": payload.get("end_time", 0),
                }
            elif event == "partial" or event == "asr_partial":
                # 中间结果
                text = payload.get("text", "")
                if on_partial:
                    await on_partial(text, payload)
            elif event == "error":
                logger.error(f"[funasr/{self.role}] error: {payload}")
                raise RuntimeError(f"FunASR error: {payload}")

    async def finish(self) -> None:
        """发送结束指令并关闭连接"""
        if self._ws and self._running:
            try:
                stop_msg = {"header": {"action": "stop", "task_id": self._task_id}}
                await self._ws.send(json.dumps(stop_msg))
            except Exception as e:
                logger.warning(f"[funasr/{self.role}] stop failed: {e}")
        if self._ws:
            await self._ws.close()
            self._ws = None
        self._running = False
        logger.info(f"[funasr/{self.role}] finished")


class FunASRDualChannel:
    """FunASR 双通道客户端（坐席 + 客户）"""
    def __init__(self, session_id: str, api_key: Optional[str] = None) -> None:
        self.session_id = session_id
        self.api_key = api_key
        self.agent_channel: Optional[FunASRChannel] = None
        self.customer_channel: Optional[FunASRChannel] = None

    async def connect(self) -> None:
        """并行建立两条通道"""
        self.agent_channel = FunASRChannel(self.session_id, "agent", self.api_key)
        self.customer_channel = FunASRChannel(self.session_id, "customer", self.api_key)
        # 并发连接
        await asyncio.gather(
            self.agent_channel.connect(),
            self.customer_channel.connect(),
        )
        logger.info(f"[funasr] dual channel connected for session={self.session_id}")

    async def send_audio(self, role: str, pcm: bytes) -> None:
        """按角色推 PCM（role: 'agent' / 'customer'）"""
        ch = self.agent_channel if role == "agent" else self.customer_channel
        if ch is None:
            raise RuntimeError(f"channel for {role} not initialized")
        await ch.send_audio(pcm)

    def stream_text(self, role: str):
        """获取转写文本流"""
        ch = self.agent_channel if role == "agent" else self.customer_channel
        if ch is None:
            raise RuntimeError(f"channel for {role} not initialized")
        return ch.receive_text()

    async def finish(self) -> None:
        """同时关闭两条通道"""
        await asyncio.gather(
            self.agent_channel.finish() if self.agent_channel else asyncio.sleep(0),
            self.customer_channel.finish() if self.customer_channel else asyncio.sleep(0),
        )
        logger.info(f"[funasr] dual channel finished for session={self.session_id}")


# 全局缓存：session_id -> FunASRDualChannel
_channel_cache: Dict[str, FunASRDualChannel] = {}


async def get_or_create_dual_channel(session_id: str) -> FunASRDualChannel:
    """获取或创建 session 的双通道客户端"""
    if session_id not in _channel_cache:
        ch = FunASRDualChannel(session_id)
        await ch.connect()
        _channel_cache[session_id] = ch
    return _channel_cache[session_id]


async def close_dual_channel(session_id: str) -> None:
    """关闭并清理 session 的双通道"""
    if session_id in _channel_cache:
        await _channel_cache[session_id].finish()
        del _channel_cache[session_id]
