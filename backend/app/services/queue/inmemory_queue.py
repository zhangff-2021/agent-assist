"""
inmemory_queue.py - 内存版 TaskQueue（降级实现）
当 RabbitMQ 不可用时使用，基于 asyncio.Queue + 后台 worker
"""
from __future__ import annotations
import asyncio
import logging
from typing import Callable, Awaitable, Dict, Optional, List, Set, Tuple
from app.services.queue.task_queue import Task, TaskQueue

logger = logging.getLogger(__name__)


class InMemoryTaskQueue:
    """进程内任务队列（降级用）"""
    def __init__(self) -> None:
        self._queues: Dict[str, asyncio.Queue] = {}
        self._handlers: Dict[str, Callable[[Task], Awaitable[None]]] = {}
        self._workers: List[asyncio.Task] = []
        self._running = False

    async def _get_queue(self, queue_name: str) -> asyncio.Queue:
        if queue_name not in self._queues:
            self._queues[queue_name] = asyncio.Queue()
        return self._queues[queue_name]

    async def enqueue(self, task: Task) -> str:
        q = await self._get_queue(task.queue)
        await q.put(task)
        logger.info(f"[inmemory] enqueued task {task.task_id} to {task.queue}")
        return task.task_id

    async def get_pending_tasks(self, queue_name: str) -> List[Task]:
        """取当前队列里所有未消费任务（仅测试用）"""
        q = await self._get_queue(queue_name)
        items = []
        while not q.empty():
            items.append(q.get_nowait())
            q.task_done()
        for it in items:
            await q.put(it)  # 放回去，不破坏顺序
        return items

    async def register_handler(self, queue: str, handler: Callable[[Task], Awaitable[None]]) -> None:
        is_new = queue not in self._handlers
        self._handlers[queue] = handler
        if is_new:
            # 新队列，启动新 worker
            await self._get_queue(queue)
            worker_count = 4
            for i in range(worker_count):
                worker = asyncio.create_task(self._worker_loop(queue, handler))
                self._workers.append(worker)
            self._running = True
            logger.info(f"[inmemory] started {worker_count} workers for {queue}")

    async def _start_workers(self) -> None:
        """为每个队列启动一个 worker"""
        for queue_name, handler in self._handlers.items():
            worker = asyncio.create_task(self._worker_loop(queue_name, handler))
            self._workers.append(worker)
        self._running = True
        logger.info(f"[inmemory] started {len(self._workers)} workers")

    async def _worker_loop(self, queue_name: str, handler: Callable[[Task], Awaitable[None]]) -> None:
        q = await self._get_queue(queue_name)
        logger.info(f"[inmemory] worker for {queue_name} started")
        while True:
            try:
                task = await q.get()
            except asyncio.CancelledError:
                break
            try:
                await handler(task)
            except Exception as e:
                logger.exception(f"[inmemory] handler for {queue_name} failed: {e}")
            finally:
                q.task_done()

    async def health_check(self) -> bool:
        return True

    async def close(self) -> None:
        for w in self._workers:
            w.cancel()
        self._workers.clear()
        self._running = False
        logger.info("[inmemory] closed")
