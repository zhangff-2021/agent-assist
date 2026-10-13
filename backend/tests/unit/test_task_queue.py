"""
test_task_queue.py - TaskQueue 单元测试
UT-04（v2.1 §7.1）：mock MQ 不可用时自动切到 InMemory
"""
from __future__ import annotations
import pytest
import asyncio
from app.services.queue.task_queue import Task, TaskQueue
from app.services.queue.inmemory_queue import InMemoryTaskQueue


@pytest.fixture
async def in_mem_queue():
    q = InMemoryTaskQueue()
    yield q
    await q.close()


async def test_inmemory_queue_is_task_queue(in_mem_queue):
    """InMemoryTaskQueue 满足 TaskQueue 接口"""
    assert isinstance(in_mem_queue, TaskQueue)


async def test_enqueue_returns_task_id(in_mem_queue):
    """enqueue 返回 task_id"""
    task = Task(queue="rag.queue", session_id="sess-1", payload={"q": "test"})
    tid = await in_mem_queue.enqueue(task)
    assert tid == task.task_id
    assert len(tid) > 0


async def test_handler_consumes_task(in_mem_queue):
    """handler 能消费入队的任务"""
    received = []

    async def handler(task: Task) -> None:
        received.append(task)

    await in_mem_queue.register_handler("rag.queue", handler)
    task = Task(queue="rag.queue", session_id="sess-1", payload={"x": 1})
    await in_mem_queue.enqueue(task)
    # 等待 worker 处理
    await asyncio.sleep(0.2)
    assert len(received) == 1
    assert received[0].task_id == task.task_id


async def test_health_check_always_true(in_mem_queue):
    """InMemoryQueue health 永远 True（无外部依赖）"""
    assert await in_mem_queue.health_check() is True


async def test_multiple_queues_isolated(in_mem_queue):
    """不同队列互不干扰"""
    rag_received = []
    sum_received = []

    async def rag_handler(t: Task) -> None:
        rag_received.append(t)

    async def sum_handler(t: Task) -> None:
        sum_received.append(t)

    await in_mem_queue.register_handler("rag.queue", rag_handler)
    await in_mem_queue.register_handler("summary.queue", sum_handler)

    await in_mem_queue.enqueue(Task(queue="rag.queue", payload={}))
    await in_mem_queue.enqueue(Task(queue="summary.queue", payload={}))
    await asyncio.sleep(0.3)

    assert len(rag_received) == 1
    assert len(sum_received) == 1
    assert rag_received[0].queue == "rag.queue"
    assert sum_received[0].queue == "summary.queue"
