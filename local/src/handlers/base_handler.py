"""Abstract base class for all task handlers."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from shared.protocol.schemas import TaskResultPayload


class BaseHandler(ABC):
    # Subclasses must set this to their task type string, e.g. "shell.exec"
    task_type: str = ""

    @abstractmethod
    async def execute(self, task_id: str, params: dict[str, Any]) -> TaskResultPayload:
        """Execute the task and return a result payload."""
        ...
