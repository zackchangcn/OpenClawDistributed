"""
Local Agent — Phase 2 entry point.

Usage:
    python -m local.src.main [--config path/to/config.yaml]
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys
import os

# Make shared/ importable when running as module from project root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))

from .auth import load_config
from .heartbeat import heartbeat_loop
from .ws_client import WsClient
from .task_executor import TaskExecutor

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


async def _run(config_path: str | None) -> None:
    cfg = load_config(config_path)
    logger.info(
        "[Agent] Starting '%s' → %s", cfg.agent_name, cfg.cloud_ws_url
    )

    client = WsClient(cfg)
    executor = TaskExecutor(client)
    await executor.start()

    await asyncio.gather(
        client.run(),
        heartbeat_loop(client),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="OpenClaw Local Agent")
    parser.add_argument("--config", default=None, help="Path to config.yaml")
    args = parser.parse_args()

    try:
        asyncio.run(_run(args.config))
    except KeyboardInterrupt:
        logger.info("[Agent] Stopped by user")


if __name__ == "__main__":
    main()
