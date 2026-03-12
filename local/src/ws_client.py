"""
WebSocket client — connects the local Agent to the cloud ws_hub.

Features:
- Sends REGISTER on connect, waits for REGISTER_ACK
- Exponential back-off reconnect (1s → 2s → 4s → … → 60s cap)
- Calls on_message(BaseMessage) for every inbound message
- send(message) for outbound messages
"""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

import websockets.legacy.client as _ws_legacy
from websockets.exceptions import ConnectionClosed

from shared.protocol.message_types import MsgType
from shared.protocol.schemas import BaseMessage, RegisterPayload, make_message
from .auth import AgentConfig

logger = logging.getLogger(__name__)

MessageHandler = Callable[[BaseMessage], Awaitable[None]]


class WsClient:
    def __init__(self, cfg: AgentConfig) -> None:
        self._cfg = cfg
        self._ws: Any = None  # websockets.WebSocketClientProtocol
        self._on_message: MessageHandler | None = None
        self._connected = asyncio.Event()
        self._running = False

    def set_message_handler(self, handler: MessageHandler) -> None:
        self._on_message = handler

    async def send(self, message: BaseMessage) -> None:
        if self._ws is None:
            raise RuntimeError("WebSocket not connected")
        await self._ws.send(message.to_json())

    async def run(self) -> None:
        """Connect loop with exponential back-off. Never returns while running."""
        self._running = True
        delay = 1.0
        while self._running:
            try:
                await self._connect_and_serve()
                delay = 1.0  # reset on clean disconnect
            except Exception as exc:
                logger.warning("[WsClient] Connection error: %s. Retrying in %.0fs", exc, delay)
                self._connected.clear()
            if not self._running:
                break
            await asyncio.sleep(delay)
            delay = min(delay * 2, 60.0)

    async def stop(self) -> None:
        self._running = False
        if self._ws:
            await self._ws.close()

    async def wait_connected(self) -> None:
        await self._connected.wait()

    # ── Internal ──────────────────────────────────────────────────────────────

    async def _connect_and_serve(self) -> None:
        url = self._cfg.cloud_ws_url
        logger.info("[WsClient] Connecting to %s ...", url)
        async with _ws_legacy.connect(url) as ws:
            self._ws = ws
            try:
                await self._register(ws)
                self._connected.set()
                await self._recv_loop(ws)
            finally:
                self._ws = None
                self._connected.clear()

    async def _register(self, ws: Any) -> None:
        reg_msg = make_message(
            RegisterPayload(
                api_key=self._cfg.api_key,
                agent_name=self._cfg.agent_name,
                capabilities=self._cfg.capabilities,
            )
        )
        await ws.send(reg_msg.to_json())
        logger.debug("[WsClient] REGISTER sent, waiting for ACK ...")

        raw = await asyncio.wait_for(ws.recv(), timeout=10.0)
        ack = BaseMessage.from_json(raw)
        if ack.msg_type != MsgType.REGISTER_ACK:
            raise RuntimeError(f"Expected REGISTER_ACK, got {ack.msg_type}")
        if not ack.payload.get("success", False):
            raise RuntimeError(f"Registration rejected: {ack.payload.get('message', '')}")
        logger.info("[WsClient] Registered as '%s'", self._cfg.agent_name)

    async def _recv_loop(self, ws: Any) -> None:
        async for raw in ws:
            msg = BaseMessage.from_json(raw)
            if self._on_message:
                try:
                    await self._on_message(msg)
                except Exception:
                    logger.exception("[WsClient] Error in message handler")
