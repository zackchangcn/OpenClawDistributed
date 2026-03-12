"""Matrix bot — receives messages from Element and sends replies."""
from __future__ import annotations

import asyncio
import logging
import re
from typing import Any

from nio import AsyncClient, MatrixRoom, RoomMessageText

from shared.protocol.task_types import TaskType
from .config import config
from .task_manager import TaskManager
from .ws_hub import hub
from .plan_service import PlanService
from .confirmation import ConfirmationManager

logger = logging.getLogger(__name__)


EXEC_PREFIX = "/exec"
HELP_COMMAND = "/help"
LIST_AGENTS_COMMAND = "/agents"
PLAN_PREFIX = "/plan"


class MatrixBot:
    def __init__(self, task_manager: TaskManager) -> None:
        self._client: AsyncClient | None = None
        self._task_manager = task_manager
        self._plan_service = PlanService()
        self._confirmation_mgr = ConfirmationManager()
        self._default_agent: str | None = None
        self._running = False

    async def start(self) -> None:
        if not config.MATRIX_HOMESERVER:
            logger.warning("[MatrixBot] MATRIX_HOMESERVER not configured, bot will not start")
            return

        self._client = AsyncClient(
            homeserver=config.MATRIX_HOMESERVER,
            user=config.MATRIX_BOT_USER,
        )

        logger.info("[MatrixBot] Logging in as %s ...", config.MATRIX_BOT_USER)
        try:
            await self._client.login(config.MATRIX_BOT_PASSWORD)
            logger.info("[MatrixBot] Logged in successfully")
        except Exception as exc:
            logger.error("[MatrixBot] Login failed: %s", exc)
            return

        self._client.add_event_callback(self._on_message, RoomMessageText)

        if config.MATRIX_ROOM_ID:
            logger.info("[MatrixBot] Joining room %s ...", config.MATRIX_ROOM_ID)
            try:
                await self._client.join(config.MATRIX_ROOM_ID)
                logger.info("[MatrixBot] Joined room successfully")
            except Exception as exc:
                logger.warning("[MatrixBot] Failed to join room: %s", exc)

        agents = hub.list_agents()
        if agents:
            self._default_agent = agents[0]["name"]
            logger.info("[MatrixBot] Default agent set to: %s", self._default_agent)

        self._running = True
        logger.info("[MatrixBot] Started and listening for messages")

        await self._client.sync_forever(timeout=30000, full_state=True)

    async def stop(self) -> None:
        self._running = False
        await self._plan_service.close()
        if self._client:
            await self._client.close()
            logger.info("[MatrixBot] Stopped")

    async def _on_message(self, room: MatrixRoom, message: RoomMessageText) -> None:
        if not message.body:
            return

        body = message.body.strip()
        sender = message.sender

        logger.info("[MatrixBot] Message from %s in %s: %s", sender, room.room_id, body)

        if body.startswith(EXEC_PREFIX):
            await self._handle_exec(room, body[len(EXEC_PREFIX):].strip())
        elif body.startswith(PLAN_PREFIX):
            await self._handle_plan(room, body[len(PLAN_PREFIX):].strip(), sender)
        elif body.startswith(HELP_COMMAND):
            await self._send_reply(room, self._get_help())
        elif body.startswith(LIST_AGENTS_COMMAND):
            await self._handle_list_agents(room)
        else:
            pending = self._check_pending_confirmation(room, body, sender)
            if pending is not None:
                return
            await self._handle_natural_language(room, body, sender)

    def _check_pending_confirmation(self, room: MatrixRoom, message: str, sender: str) -> bool | None:
        for plan_id in list(self._confirmation_mgr._pending.keys()):
            result = self._confirmation_mgr.check_confirmation(plan_id, message, sender)
            if result is True:
                asyncio.create_task(self._execute_plan(room, plan_id, sender))
                return True
            elif result is False:
                asyncio.create_task(self._send_reply(room, "❌ Plan cancelled."))
                return False
        return None

    async def _handle_exec(self, room: MatrixRoom, command: str) -> None:
        if not command:
            await self._send_reply(room, "Usage: /exec <shell command>")
            return

        if not self._default_agent:
            await self._send_reply(room, "No agents connected. Please connect an agent first.")
            return

        await self._send_reply(room, f"Executing on {self._default_agent}: `{command}`")

        try:
            result = await self._task_manager.execute_task(
                agent_name=self._default_agent,
                task_type=TaskType.SHELL_EXEC,
                params={"command": command},
                description=f"Shell command: {command}",
            )

            if result["msg_type"] == "TASK_RESULT":
                payload = result["payload"]
                output = payload.get("output", "")
                if output:
                    await self._send_reply(room, f"✅ Output:\n```\n{output}\n```")
                else:
                    await self._send_reply(room, "✅ Command completed (no output)")
            else:
                error = result.get("payload", {}).get("error", "Unknown error")
                await self._send_reply(room, f"❌ Error: {error}")

        except Exception as exc:
            logger.exception("[MatrixBot] Task execution failed")
            await self._send_reply(room, f"❌ Execution failed: {exc}")

    async def _handle_plan(self, room: MatrixRoom, intent: str, sender: str) -> None:
        if not intent:
            await self._send_reply(room, "Usage: /plan <describe what you want to do>")
            return

        if not self._default_agent:
            await self._send_reply(room, "No agents connected. Please connect an agent first.")
            return

        await self._send_reply(room, f"🤔 Generating plan for: {intent}")

        try:
            plan = await self._plan_service.generate_plan(intent)
            summary = self._plan_service.summarize_plan(plan)

            await self._send_reply(room, summary)

            if plan.confirm_required:
                self._confirmation_mgr.create_confirmation(
                    plan.plan_id,
                    sender,
                    room.room_id,
                    summary,
                )
                await self._send_reply(
                    room,
                    "⚠️ This plan requires confirmation. Reply with 'confirm' or 'cancel'."
                )
            else:
                await self._execute_plan(room, plan.plan_id, sender)

        except Exception as exc:
            logger.exception("[MatrixBot] Plan generation failed")
            await self._send_reply(room, f"❌ Plan generation failed: {exc}")

    async def _execute_plan(self, room: MatrixRoom, plan_id: str, sender: str) -> None:
        pending = self._confirmation_mgr.get_pending(plan_id)
        if not pending:
            logger.warning("[MatrixBot] No pending plan found for %s", plan_id)
            return

        await self._send_reply(room, "🚀 Executing plan...")

        context = {"agent_name": self._default_agent}
        try:
            plan = await self._plan_service.generate_plan(pending.plan_summary, context)
        except Exception as exc:
            logger.exception("[MatrixBot] Failed to regenerate plan for execution")
            await self._send_reply(room, f"❌ Plan execution failed: {exc}")
            return

        results = []
        for step in plan.steps:
            await self._send_reply(room, f"📌 Step {step.step_id}: {step.description}")

            try:
                result = await self._task_manager.execute_task(
                    agent_name=self._default_agent,
                    task_type=step.task_type,
                    params=step.params,
                    description=step.description,
                )

                if result["msg_type"] == "TASK_RESULT":
                    output = result.get("payload", {}).get("output", "")
                    results.append((step.step_id, True, output))
                else:
                    error = result.get("payload", {}).get("error", "Unknown error")
                    results.append((step.step_id, False, error))
                    await self._send_reply(room, f"❌ Step {step.step_id} failed: {error}")
                    break
            except Exception as exc:
                logger.exception("[MatrixBot] Step %d failed", step.step_id)
                results.append((step.step_id, False, str(exc)))
                await self._send_reply(room, f"❌ Step {step.step_id} failed: {exc}")
                break

        success_count = sum(1 for _, success, _ in results if success)
        await self._send_reply(
            room,
            f"✅ Plan completed: {success_count}/{len(plan.steps)} steps successful"
        )

    async def _handle_natural_language(self, room: MatrixRoom, message: str, sender: str) -> None:
        if not self._default_agent:
            await self._send_reply(
                room,
                f"I received: {message}\n\n"
                "No agents connected. Connect an agent first, then I can help you execute tasks.\n"
                f"Type {HELP_COMMAND} for available commands."
            )
            return

        await self._handle_plan(room, message, sender)

    async def _handle_list_agents(self, room: MatrixRoom) -> None:
        agents = hub.list_agents()
        if not agents:
            await self._send_reply(room, "No agents connected.")
            return

        lines = ["**Connected Agents:**"]
        for agent in agents:
            status = "� Online"
            lines.append(f"- {agent['name']}: {status} (capabilities: {', '.join(agent['capabilities'])})")

        await self._send_reply(room, "\n".join(lines))

    async def _send_reply(self, room: MatrixRoom, text: str) -> None:
        if self._client:
            await self._client.room_send(
                room_id=room.room_id,
                message_type="m.room.message",
                content={
                    "msgtype": "m.text",
                    "body": text,
                },
            )

    def _get_help(self) -> str:
        return """**OpenClaw Bot Commands:**

- `/exec <command>` - Execute a shell command directly
- `/plan <task description>` - Generate and execute a plan from natural language
- `/agents` - List connected agents
- `/help` - Show this help message

**Examples:**
```
/exec echo hello
/plan list all files in my projects folder
/plan format all javascript files and commit to git
```

**Natural Language:**
You can also send plain text and I'll generate a plan automatically. Low-risk operations execute automatically, while high-risk operations require confirmation."""
