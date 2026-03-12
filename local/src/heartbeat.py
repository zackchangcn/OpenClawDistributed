"""Send HEARTBEAT every 30 seconds with system resource metrics."""
from __future__ import annotations

import asyncio
import logging

import psutil

from shared.protocol.schemas import HeartbeatPayload, make_message
from .ws_client import WsClient

logger = logging.getLogger(__name__)

INTERVAL = 30  # seconds


async def heartbeat_loop(client: WsClient) -> None:
    """Run forever; send heartbeat after waiting for initial connection."""
    await client.wait_connected()
    while True:
        try:
            payload = HeartbeatPayload(
                cpu_percent=psutil.cpu_percent(interval=0.5),
                mem_percent=psutil.virtual_memory().percent,
                disk_free_gb=psutil.disk_usage("/").free / (1024 ** 3),
            )
            await client.send(make_message(payload))
            logger.debug(
                "[Heartbeat] cpu=%.1f%% mem=%.1f%% disk_free=%.1fGB",
                payload.cpu_percent,
                payload.mem_percent,
                payload.disk_free_gb,
            )
        except Exception as exc:
            logger.warning("[Heartbeat] Failed to send: %s", exc)
        await asyncio.sleep(INTERVAL)
