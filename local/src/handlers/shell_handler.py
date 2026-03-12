"""Shell command handler — executes shell commands on the local machine."""
from __future__ import annotations

import asyncio
import logging
import os
import re
from pathlib import Path
from typing import Any

from shared.protocol.schemas import TaskResultPayload, TaskErrorPayload
from shared.protocol.task_types import TaskType
from .base_handler import BaseHandler
from ..auth import load_config

logger = logging.getLogger(__name__)

BLACKLISTED_COMMANDS = [
    r"rm\s+-rf\s+/",
    r"mkfs",
    r"dd\s+if=.*of=/dev/",
    r">\s*/dev/sd",
    r"chmod\s+-R\s+777\s+/",
    r"chown\s+-R",
    r":\(\)\{",  
    r"fork\(\)",
]

BLACKLISTED_PATTERNS = [re.compile(p, re.IGNORECASE) for p in BLACKLISTED_COMMANDS]


def _is_command_allowed(command: str) -> bool:
    for pattern in BLACKLISTED_PATTERNS:
        if pattern.search(command):
            return False
    return True


def _resolve_path(command: str, allowed_dirs: list[str]) -> str:
    if not allowed_dirs:
        return command

    resolved = []
    for part in command.split():
        if part.startswith("~") or part.startswith("/") or part.startswith("."):
            expanded = os.path.expanduser(part)
            if not any(expanded.startswith(d) for d in allowed_dirs):
                raise ValueError(f"Path '{part}' is not in allowed directories: {allowed_dirs}")
            resolved.append(expanded)
        else:
            resolved.append(part)
    return " ".join(resolved)


class ShellHandler(BaseHandler):
    task_type = TaskType.SHELL_EXEC

    async def execute(self, task_id: str, params: dict[str, Any]) -> TaskResultPayload | TaskErrorPayload:
        command = params.get("command", "")
        if not command:
            return TaskErrorPayload(task_id=task_id, error="No command provided")

        if not _is_command_allowed(command):
            logger.warning("[Shell] Blocked dangerous command: %s", command)
            return TaskErrorPayload(task_id=task_id, error="Command is not allowed (blacklist)")

        try:
            cfg = load_config()
            command = _resolve_path(command, cfg.allowed_dirs)
        except ValueError as e:
            return TaskErrorPayload(task_id=task_id, error=str(e))
        except Exception:
            pass

        logger.info("[Shell] Executing: %s", command)

        try:
            process = await asyncio.create_subprocess_shell(
                command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await process.communicate()

            output = stdout.decode("utf-8", errors="replace")
            error = stderr.decode("utf-8", errors="replace")

            if process.returncode != 0:
                logger.warning("[Shell] Command failed with code %d: %s", process.returncode, error)
                return TaskErrorPayload(
                    task_id=task_id,
                    error=f"Command failed (exit {process.returncode}): {error or output}",
                )

            logger.info("[Shell] Command completed successfully")
            return TaskResultPayload(
                task_id=task_id,
                success=True,
                output=output,
                metadata={"exit_code": process.returncode},
            )

        except asyncio.TimeoutError:
            return TaskErrorPayload(task_id=task_id, error="Command timed out")
        except Exception as exc:
            logger.exception("[Shell] Command execution failed: %s", exc)
            return TaskErrorPayload(task_id=task_id, error=str(exc))
