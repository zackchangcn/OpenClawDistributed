"""Plan service — uses LLM to generate execution plans from natural language."""
from __future__ import annotations

import json
import logging
from typing import Any

import aiohttp

from shared.protocol.schemas import Plan, PlanStep
from shared.protocol.task_types import TaskType
from .config import config

logger = logging.getLogger(__name__)


RISKY_KEYWORDS = [
    "delete", "remove", "rm ", "unlink",
    "git push", "git force-push",
    "chmod 777", "chown",
    "shutdown", "reboot", "halt",
    "kill -9", "killall",
    "dd if=", "mkfs",
    "curl | sh", "wget | sh",
    ">", ">>",  # file redirection
]


def _is_risky(intent: str) -> bool:
    intent_lower = intent.lower()
    return any(keyword in intent_lower for keyword in RISKY_KEYWORDS)


class PlanService:
    def __init__(self) -> None:
        self._session: aiohttp.ClientSession | None = None

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession()
        return self._session

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()

    async def generate_plan(self, intent: str, context: dict[str, Any] = None) -> Plan:
        if not config.LLM_API_KEY:
            logger.warning("[PlanService] No LLM_API_KEY configured, using fallback")
            return self._fallback_plan(intent)

        confirm_required = _is_risky(intent)

        try:
            plan = await self._call_llm(intent, context or {})
            plan.confirm_required = confirm_required
            return plan
        except Exception as exc:
            logger.error("[PlanService] LLM call failed: %s", exc)
            return self._fallback_plan(intent, error=str(exc))

    async def _call_llm(self, intent: str, context: dict[str, Any]) -> Plan:
        session = await self._get_session()

        system_prompt = """You are a task planning assistant for a distributed AI agent system.
The user wants to execute a task on their local machine through a remote agent.

Available task types:
- shell.exec: Execute a shell command
- file.read: Read a file
- file.write: Write content to a file
- git.exec: Execute a git command

Generate a plan with steps. Each step should:
1. Have a clear description
2. Specify the task type
3. Provide the necessary parameters
4. Declare dependencies on previous steps if needed

Respond ONLY with a JSON object in this format:
{
  "plan_id": "unique-id",
  "intent": "user's original intent",
  "confirm_required": true/false,
  "steps": [
    {
      "step_id": 1,
      "task_type": "shell.exec",
      "params": {"command": "..."},
      "description": "...",
      "depends_on": []
    }
  ]
}"""

        user_prompt = f"""User intent: {intent}

Context: {json.dumps(context)}

Generate a plan:"""

        payload = {
            "model": config.LLM_MODEL,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.7,
            "max_tokens": 2000,
        }

        headers = {
            "Authorization": f"Bearer {config.LLM_API_KEY}",
            "Content-Type": "application/json",
        }

        async with session.post(
            "https://api.anthropic.com/v1/messages",
            headers=headers,
            json=payload,
        ) as resp:
            if resp.status != 200:
                text = await resp.text()
                raise RuntimeError(f"LLM API error: {resp.status} - {text}")

            data = await resp.json()
            content = data.get("content", [{}])[0].get("text", "")

            try:
                plan_data = json.loads(content)
                return Plan(**plan_data)
            except json.JSONDecodeError as exc:
                logger.warning("[PlanService] Failed to parse LLM response as JSON: %s", exc)
                return self._fallback_plan(intent, error="Failed to parse LLM response")

    def _fallback_plan(self, intent: str, error: str = None) -> Plan:
        if error:
            logger.warning("[PlanService] Using fallback plan due to: %s", error)

        command = intent.strip()
        if not command:
            command = "echo 'No command specified'"

        return Plan(
            intent=intent,
            confirm_required=_is_risky(intent),
            steps=[
                PlanStep(
                    step_id=1,
                    task_type=TaskType.SHELL_EXEC,
                    params={"command": command},
                    description=f"Execute: {command}",
                    depends_on=[],
                )
            ],
        )

    def summarize_plan(self, plan: Plan) -> str:
        lines = [f"📋 Plan: {plan.intent}"]
        lines.append(f"")
        lines.append(f"Steps ({len(plan.steps)}):")

        for step in plan.steps:
            deps = f" (depends on: {step.depends_on})" if step.depends_on else ""
            lines.append(f"  {step.step_id}. {step.description}{deps}")

        if plan.confirm_required:
            lines.append("")
            lines.append("⚠️ This plan requires confirmation before execution.")

        return "\n".join(lines)
