"""
factory.py - TaskQueue 工厂
根据配置选择 InMemory 或 RabbitMQ 实现
"""
from __future__ import annotations
from typing import Optional, List, Dict, Set, Tuple
import logging
from app.core.config import settings
from app.services.queue.task_queue import TaskQueue
from app.services.queue.inmemory_queue import InMemoryTaskQueue
from app.services.queue.rabbitmq_queue import RabbitMQTaskQueue

logger = logging.getLogger(__name__)

_queue_instance: Optional[TaskQueue] = None


async def get_task_queue() -> TaskQueue:
    """获取 TaskQueue 单例（按配置自动选择实现）"""
    global _queue_instance
    if _queue_instance is not None:
        return _queue_instance

    if settings.task_queue_fallback == "rabbitmq":
        try:
            q = RabbitMQTaskQueue()
            await q.connect()
            _queue_instance = q
            logger.info("[queue] using RabbitMQ")
            return _queue_instance
        except Exception as e:
            logger.warning(f"[queue] RabbitMQ unavailable, falling back to InMemory: {e}")

    # fallback to in-memory
    _queue_instance = InMemoryTaskQueue()
    logger.info("[queue] using InMemory (fallback)")
    return _queue_instance


async def close_task_queue() -> None:
    global _queue_instance
    if _queue_instance is not None:
        await _queue_instance.close()
        _queue_instance = None
