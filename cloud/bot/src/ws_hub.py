"""
WebSocket hub — manages Agent connections on the cloud side.

Endpoint: /ws/agent
Protocol: BaseMessage JSON frames
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect

from shared.protocol.message_types import MsgType
from shared.protocol.schemas import (
    BaseMessage,
    HeartbeatAckPayload,
    RegisterAckPayload,
    TaskResultPayload,
    TaskErrorPayload,
    make_message,
)
from .config import config

logger = logging.getLogger(__name__)


class AgentInfo:
    def __init__(self, name: str, ws: WebSocket, capabilities: list[str]):
        self.name = name
        self.ws = ws
        self.capabilities = capabilities
        self.last_seen: datetime = datetime.now(timezone.utc)
        self.cpu: float = 0.0
        self.mem: float = 0.0
        self.disk_free: float = 0.0


class WsHub:
    def __init__(self) -> None:
        self._agents: dict[str, AgentInfo] = {}
        # task_id → Future resolved when result arrives
        self._pending: dict[str, asyncio.Future[dict[str, Any]]] = {}

    # ── Public API ────────────────────────────────────────────────────────────

    async def handle(self, ws: WebSocket) -> None:
        """Main handler for an incoming WebSocket connection."""
        await ws.accept()
        agent_name: str | None = None
        try:
            agent_name = await self._register(ws)
            if agent_name is None:
                return
            await self._serve(agent_name, ws)
        except WebSocketDisconnect:
            logger.info("[Hub] Agent '%s' disconnected", agent_name or "unknown")
        finally:
            if agent_name and agent_name in self._agents:
                del self._agents[agent_name]
                logger.info("[Hub] Agent '%s' removed from registry", agent_name)

    async def send_to_agent(self, agent_name: str, message: BaseMessage) -> None:
        """Send a message to a named agent. Raises if agent is offline."""
        info = self._agents.get(agent_name)
        if info is None:
            raise RuntimeError(f"Agent '{agent_name}' is not connected")
        await info.ws.send_text(message.to_json())

    async def wait_for_result(
        self, task_id: str, timeout: float = 310.0
    ) -> dict[str, Any]:
        """Block until a TASK_RESULT or TASK_ERROR arrives for task_id."""
        loop = asyncio.get_event_loop()
        fut: asyncio.Future[dict[str, Any]] = loop.create_future()
        self._pending[task_id] = fut
        try:
            return await asyncio.wait_for(fut, timeout=timeout)
        finally:
            self._pending.pop(task_id, None)

    def list_agents(self) -> list[dict[str, Any]]:
        return [
            {
                "name": a.name,
                "capabilities": a.capabilities,
                "last_seen": a.last_seen.isoformat(),
                "cpu": a.cpu,
                "mem": a.mem,
                "disk_free": a.disk_free,
            }
            for a in self._agents.values()
        ]

    # ── Internal ──────────────────────────────────────────────────────────────

    async def _register(self, ws: WebSocket) -> str | None:
        """Wait for REGISTER, authenticate, reply ACK. Returns agent_name or None."""
        raw = await ws.receive_text()
        msg = BaseMessage.from_json(raw)
        if msg.msg_type != MsgType.REGISTER:
            await ws.send_text(
                make_message(
                    RegisterAckPayload(success=False, message="Expected REGISTER first")
                ).to_json()
            )
            await ws.close()
            return None

        api_key = msg.payload.get("api_key", "")
        if api_key != config.AGENT_API_KEY:
            await ws.send_text(
                make_message(
                    RegisterAckPayload(success=False, message="Invalid API key")
                ).to_json()
            )
            await ws.close()
            logger.warning("[Hub] Rejected connection with invalid API key")
            return None

        agent_name: str = msg.payload.get("agent_name", "unknown")
        capabilities: list[str] = msg.payload.get("capabilities", [])
        self._agents[agent_name] = AgentInfo(agent_name, ws, capabilities)

        await ws.send_text(
            make_message(
                RegisterAckPayload(success=True, message=f"Welcome, {agent_name}")
            ).to_json()
        )
        logger.info(
            "[Hub] Agent '%s' registered (capabilities: %s)", agent_name, capabilities
        )
        return agent_name

    async def _serve(self, agent_name: str, ws: WebSocket) -> None:
        """Read loop after successful registration."""
        while True:
            raw = await ws.receive_text()
            msg = BaseMessage.from_json(raw)
            await self._dispatch(agent_name, msg)

    async def _dispatch(self, agent_name: str, msg: BaseMessage) -> None:
        info = self._agents.get(agent_name)
        if info is None:
            return

        if msg.msg_type == MsgType.HEARTBEAT:
            info.last_seen = datetime.now(timezone.utc)
            info.cpu = msg.payload.get("cpu_percent", 0.0)
            info.mem = msg.payload.get("mem_percent", 0.0)
            info.disk_free = msg.payload.get("disk_free_gb", 0.0)
            logger.debug(
                "[Hub] Heartbeat from '%s': cpu=%.1f%% mem=%.1f%%",
                agent_name, info.cpu, info.mem,
            )
            await info.ws.send_text(make_message(HeartbeatAckPayload()).to_json())

        elif msg.msg_type in (MsgType.TASK_RESULT, MsgType.TASK_ERROR):
            task_id = msg.payload.get("task_id", "")
            fut = self._pending.get(task_id)
            if fut and not fut.done():
                fut.set_result({"msg_type": msg.msg_type, "payload": msg.payload})
            if msg.msg_type == MsgType.TASK_RESULT:
                logger.info("[Hub] Task '%s' completed by '%s'", task_id, agent_name)
            else:
                logger.warning(
                    "[Hub] Task '%s' failed on '%s': %s",
                    task_id, agent_name, msg.payload.get("error", ""),
                )

        elif msg.msg_type == MsgType.TASK_ACCEPTED:
            logger.info(
                "[Hub] Agent '%s' accepted task '%s'",
                agent_name, msg.payload.get("task_id", ""),
            )

        elif msg.msg_type == MsgType.TASK_PROGRESS:
            logger.info(
                "[Hub] Task '%s' progress %d%%: %s",
                msg.payload.get("task_id", ""),
                msg.payload.get("progress", 0),
                msg.payload.get("message", ""),
            )


# Singleton
hub = WsHub()
