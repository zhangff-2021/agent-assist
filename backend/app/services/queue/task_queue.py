"""
task_queue.py - TaskQueue 抽象接口
对应 v2.1 设计文档 §4.4.3
"""
from __future__ import annotations
from typing import Protocol, Callable, Awaitable, runtime_checkable, Optional, List, Dict, Set, Tuple
from dataclasses import dataclass, field
from datetime import datetime, timezone
import uuid


@dataclass
class Task:
    """任务对象（双实现共享）"""
    task_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    queue: str = ""                              # rag.queue / summary.queue / audit.queue
    session_id: str = ""
    payload: dict = field(default_factory=dict)
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    max_retries: int = 3

    def to_dict(self) -> dict:
        return {
            "task_id": self.task_id,
            "queue": self.queue,
            "session_id": self.session_id,
            "payload": self.payload,
            "created_at": self.created_at.isoformat(),
            "max_retries": self.max_retries,
        }


@runtime_checkable
class TaskQueue(Protocol):
    """任务队列接口（双实现都遵守这个）"""
    async def enqueue(self, task: Task) -> str: ...
    async def register_handler(self, queue: str, handler: Callable[[Task], Awaitable[None]]) -> None: ...
    async def health_check(self) -> bool: ...
    async def close(self) -> None: ...
