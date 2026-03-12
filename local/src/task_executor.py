"""Task executor — receives TASK_ASSIGN, dispatches to handler, returns result."""
from __future__ import annotations

import asyncio
import logging
from typing import Any

from shared.protocol.message_types import MsgType
from shared.protocol.schemas import (
    BaseMessage,
    TaskAcceptedPayload,
    TaskProgressPayload,
    TaskResultPayload,
    TaskErrorPayload,
    TaskAssignPayload,
    make_message,
)
from .handlers.registry import registry
from .ws_client import WsClient

logger = logging.getLogger(__name__)


class TaskExecutor:
    def __init__(self, client: WsClient) -> None:
        self._client = client
        self._running_tasks: dict[str, asyncio.Task] = {}

    async def start(self) -> None:
        registry.auto_discover()
        logger.info("[Executor] Loaded handlers: %s", registry.list_types())
        self._client.set_message_handler(self._on_message)

    async def _on_message(self, msg: BaseMessage) -> None:
        if msg.msg_type == MsgType.TASK_ASSIGN:
            await self._handle_task(msg)

    async def _handle_task(self, msg: BaseMessage) -> None:
        payload = TaskAssignPayload(**msg.payload)
        task_id = payload.task_id
        logger.info(
            "[Executor] Received task %s: %s (%s)",
            task_id,
            payload.task_type,
            payload.description,
        )

        await self._client.send(make_message(TaskAcceptedPayload(task_id=task_id)))

        handler = registry.get(payload.task_type)
        if handler is None:
            logger.error("[Executor] No handler for task type '%s'", payload.task_type)
            await self._client.send(
                make_message(
                    TaskErrorPayload(
                        task_id=task_id,
                        error=f"No handler for task type: {payload.task_type}",
                    )
                )
            )
            return

        task = asyncio.create_task(
            self._execute_with_timeout(task_id, handler, payload),
            name=f"task_{task_id}",
        )
        self._running_tasks[task_id] = task
        task.add_done_callback(lambda _: self._running_tasks.pop(task_id, None))

    async def _execute_with_timeout(
        self,
        task_id: str,
        handler: Any,
        payload: TaskAssignPayload,
    ) -> None:
        try:
            await self._client.send(
                make_message(TaskProgressPayload(task_id=task_id, progress=0, message="Starting"))
            )
            result = await asyncio.wait_for(
                handler.execute(task_id, payload.params),
                timeout=payload.timeout_s,
            )
            await self._client.send(make_message(result))
            logger.info("[Executor] Task %s completed successfully", task_id)
        except asyncio.TimeoutError:
            logger.warning("[Executor] Task %s timed out after %ds", task_id, payload.timeout_s)
            await self._client.send(
                make_message(TaskErrorPayload(task_id=task_id, error="Task timed out"))
            )
        except Exception as exc:
            logger.exception("[Executor] Task %s failed: %s", task_id, exc)
            await self._client.send(
                make_message(TaskErrorPayload(task_id=task_id, error=str(exc)))
            )

    async def cancel_task(self, task_id: str) -> bool:
        task = self._running_tasks.get(task_id)
        if task and not task.done():
            task.cancel()
            logger.info("[Executor] Task %s cancelled", task_id)
            return True
        return False
