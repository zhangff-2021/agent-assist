"""
rabbitmq_queue.py - RabbitMQ 版 TaskQueue
基于 aio-pika，生产实现
"""
from __future__ import annotations
import asyncio
import json
import logging
from typing import Callable, Awaitable, Dict, Optional, List, Set, Tuple
import aio_pika

from app.core.config import settings
from app.services.queue.task_queue import Task, TaskQueue

logger = logging.getLogger(__name__)


class RabbitMQTaskQueue:
    """RabbitMQ 任务队列"""
    def __init__(self, url: Optional[str] = None) -> None:
        self._url = url or settings.rabbitmq_url
        self._connection: aio_pika.abc.Optional[AbstractRobustConnection] = None
        self._channel: aio_pika.abc.Optional[AbstractRobustChannel] = None
        self._handlers: Dict[str, Callable[[Task], Awaitable[None]]] = {}
        self._consumer_tags: List[str] = []
        self._connected = False

    async def connect(self) -> None:
        """建立连接（首次入队或注册 handler 时自动调用）"""
        if self._connected:
            return
        try:
            self._connection = await aio_pika.connect_robust(self._url, timeout=5)
            self._channel = await self._connection.channel()
            await self._channel.set_qos(prefetch_count=10)
            self._connected = True
            logger.info(f"[rabbitmq] connected to {self._url}")
        except Exception as e:
            logger.warning(f"[rabbitmq] connect failed: {e}")
            self._connected = False
            raise

    async def _ensure_channel(self) -> aio_pika.abc.AbstractRobustChannel:
        if not self._connected:
            await self.connect()
        assert self._channel is not None
        return self._channel

    async def enqueue(self, task: Task) -> str:
        channel = await self._ensure_channel()
        await channel.default_exchange.publish(
            aio_pika.Message(
                body=json.dumps(task.to_dict()).encode("utf-8"),
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            ),
            routing_key=task.queue,
        )
        logger.info(f"[rabbitmq] enqueued task {task.task_id} to {task.queue}")
        return task.task_id

    async def register_handler(self, queue: str, handler: Callable[[Task], Awaitable[None]]) -> None:
        self._handlers[queue] = handler
        channel = await self._ensure_channel()
        # 声明队列（幂等）
        await channel.declare_queue(queue, durable=True)
        # 注册消费者
        async def _on_message(message: aio_pika.abc.AbstractIncomingMessage) -> None:
            async with message.process():
                try:
                    data = json.loads(message.body.decode("utf-8"))
                    task = Task(**data)
                    await handler(task)
                except Exception as e:
                    logger.exception(f"[rabbitmq] handler for {queue} failed: {e}")
                    raise
        consumer_tag = await channel.consume(queue, _on_message)
        if consumer_tag:
            self._consumer_tags.append(consumer_tag)
        logger.info(f"[rabbitmq] consumer registered for {queue}")

    async def health_check(self) -> bool:
        if not self._connection:
            return False
        return not self._connection.is_closed

    async def close(self) -> None:
        if self._channel:
            await self._channel.close()
        if self._connection:
            await self._connection.close()
        self._connected = False
        logger.info("[rabbitmq] closed")
