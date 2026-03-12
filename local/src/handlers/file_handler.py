"""File handler — reads and writes files with directory whitelist enforcement."""
from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

from shared.protocol.schemas import TaskResultPayload, TaskErrorPayload
from shared.protocol.task_types import TaskType
from .base_handler import BaseHandler
from ..auth import load_config

logger = logging.getLogger(__name__)

MAX_FILE_SIZE = 10 * 1024 * 1024


def _resolve_and_validate_path(file_path: str, allowed_dirs: list[str], must_exist: bool = False) -> Path:
    if not allowed_dirs:
        raise ValueError("No allowed directories configured")

    resolved = Path(os.path.expanduser(file_path)).resolve()

    if not any(str(resolved).startswith(os.path.expanduser(d).rstrip(os.sep) + os.sep) for d in allowed_dirs):
        raise ValueError(f"Path '{file_path}' is not in allowed directories: {allowed_dirs}")

    if must_exist and not resolved.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    return resolved


class FileReadHandler(BaseHandler):
    task_type = TaskType.FILE_READ

    async def execute(self, task_id: str, params: dict[str, Any]) -> TaskResultPayload | TaskErrorPayload:
        file_path = params.get("path", "")
        if not file_path:
            return TaskErrorPayload(task_id=task_id, error="No path provided")

        try:
            cfg = load_config()
            resolved = _resolve_and_validate_path(file_path, cfg.allowed_dirs, must_exist=True)

            if not resolved.is_file():
                return TaskErrorPayload(task_id=task_id, error=f"Not a file: {file_path}")

            size = resolved.stat().st_size
            if size > MAX_FILE_SIZE:
                return TaskErrorPayload(task_id=task_id, error=f"File too large: {size} bytes (max: {MAX_FILE_SIZE})")

            content = resolved.read_text(encoding="utf-8")

            logger.info("[FileRead] Read %d bytes from %s", size, file_path)
            return TaskResultPayload(
                task_id=task_id,
                success=True,
                output=content,
                metadata={"path": str(resolved), "size": size},
            )

        except PermissionError:
            return TaskErrorPayload(task_id=task_id, error="Permission denied")
        except FileNotFoundError as e:
            return TaskErrorPayload(task_id=task_id, error=str(e))
        except UnicodeDecodeError:
            return TaskErrorPayload(task_id=task_id, error="File is not valid UTF-8 text")
        except Exception as exc:
            logger.exception("[FileRead] Failed to read file: %s", exc)
            return TaskErrorPayload(task_id=task_id, error=str(exc))


class FileWriteHandler(BaseHandler):
    task_type = TaskType.FILE_WRITE

    async def execute(self, task_id: str, params: dict[str, Any]) -> TaskResultPayload | TaskErrorPayload:
        file_path = params.get("path", "")
        content = params.get("content", "")

        if not file_path:
            return TaskErrorPayload(task_id=task_id, error="No path provided")

        try:
            cfg = load_config()
            resolved = _resolve_and_validate_path(file_path, cfg.allowed_dirs)

            resolved.parent.mkdir(parents=True, exist_ok=True)
            resolved.write_text(content, encoding="utf-8")

            size = len(content.encode("utf-8"))
            logger.info("[FileWrite] Wrote %d bytes to %s", size, file_path)
            return TaskResultPayload(
                task_id=task_id,
                success=True,
                output=f"Wrote {size} bytes to {file_path}",
                metadata={"path": str(resolved), "size": size},
            )

        except PermissionError:
            return TaskErrorPayload(task_id=task_id, error="Permission denied")
        except Exception as exc:
            logger.exception("[FileWrite] Failed to write file: %s", exc)
            return TaskErrorPayload(task_id=task_id, error=str(exc))
