"""Task manager — creates, assigns, and tracks tasks on the cloud side."""
from __future__ import annotations

import logging
from typing import Any

from shared.protocol.message_types import MsgType
from shared.protocol.schemas import (
    BaseMessage,
    TaskAssignPayload,
    make_message,
)
from shared.protocol.task_types import TaskType

logger = logging.getLogger(__name__)


class TaskManager:
    def __init__(self, ws_hub) -> None:
        self._hub = ws_hub

    async def execute_task(
        self,
        agent_name: str,
        task_type: TaskType,
        params: dict[str, Any],
        description: str = "",
        timeout_s: int = 300,
    ) -> dict[str, Any]:
        task_payload = TaskAssignPayload(
            task_type=task_type,
            params=params,
            description=description,
            timeout_s=timeout_s,
        )
        task_id = task_payload.task_id

        logger.info(
            "[TaskManager] Assigning task %s to agent '%s': %s",
            task_id,
            agent_name,
            description or task_type,
        )

        msg = make_message(task_payload)
        await self._hub.send_to_agent(agent_name, msg)

        try:
            result = await self._hub.wait_for_result(task_id, timeout=timeout_s + 10)
            logger.info("[TaskManager] Task %s result received", task_id)
            return result
        except TimeoutError:
            logger.warning("[TaskManager] Task %s timed out waiting for result", task_id)
            return {
                "msg_type": MsgType.TASK_ERROR,
                "payload": {"task_id": task_id, "error": "Task execution timed out"},
            }

    async def cancel_task(self, agent_name: str, task_id: str) -> None:
        cancel_msg = make_message(
            BaseMessage(
                msg_type=MsgType.TASK_CANCEL,
                payload={"task_id": task_id},
            )
        )
        await self._hub.send_to_agent(agent_name, cancel_msg)
        logger.info("[TaskManager] Sent cancellation for task %s to agent '%s'", task_id, agent_name)
