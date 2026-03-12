"""Auto-discovery and registration of task handlers."""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .base_handler import BaseHandler

logger = logging.getLogger(__name__)


class HandlerRegistry:
    def __init__(self) -> None:
        self._handlers: dict[str, "BaseHandler"] = {}

    def register(self, handler: "BaseHandler") -> None:
        if not handler.task_type:
            raise ValueError(f"Handler {type(handler).__name__} has no task_type set")
        self._handlers[handler.task_type] = handler
        logger.debug("[Registry] Registered handler for '%s'", handler.task_type)

    def get(self, task_type: str) -> "BaseHandler | None":
        return self._handlers.get(task_type)

    def list_types(self) -> list[str]:
        return list(self._handlers.keys())

    def auto_discover(self) -> None:
        """Manually register built-in handlers."""
        try:
            from .shell_handler import ShellHandler
            self.register(ShellHandler())
            logger.info("[Registry] Registered ShellHandler")
        except Exception as e:
            logger.warning("[Registry] Failed to register ShellHandler: %s", e)

        try:
            from .file_handler import FileReadHandler, FileWriteHandler
            self.register(FileReadHandler())
            self.register(FileWriteHandler())
            logger.info("[Registry] Registered FileReadHandler and FileWriteHandler")
        except Exception as e:
            logger.warning("[Registry] Failed to register file handlers: %s", e)


# Singleton
registry = HandlerRegistry()
