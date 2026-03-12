"""
Cloud Bot — Phase 3 entry point.

Starts the FastAPI server with the WebSocket hub, TaskManager, and optional MatrixBot.
"""
import asyncio
import logging
import sys
import os

# Make shared/ importable when running directly
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
# cloud/bot/src → project root

import uvicorn
from fastapi import FastAPI
from fastapi.websockets import WebSocket

from .config import config
from .ws_hub import hub
from .task_manager import TaskManager

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(title="OpenClaw Cloud Bot")
task_manager = TaskManager(hub)

try:
    from .matrix_bot import MatrixBot
    matrix_bot = MatrixBot(task_manager)
    MATRIX_AVAILABLE = True
except ImportError:
    matrix_bot = None
    MATRIX_AVAILABLE = False
    logger.warning("[Main] Matrix Bot not available (missing dependencies)")


@app.websocket("/ws/agent")
async def ws_agent(ws: WebSocket) -> None:
    await hub.handle(ws)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "agents": hub.list_agents()}


@app.post("/task/execute")
async def execute_task(
    agent_name: str,
    task_type: str,
    params: dict,
    description: str = "",
    timeout_s: int = 300,
) -> dict:
    from shared.protocol.task_types import TaskType
    result = await task_manager.execute_task(
        agent_name=agent_name,
        task_type=TaskType(task_type),
        params=params,
        description=description,
        timeout_s=timeout_s,
    )
    return result


def main() -> None:
    config.validate()
    logger.info("Starting OpenClaw Cloud Bot on %s:%d", config.HOST, config.PORT)

    async def run_services():
        tasks = [
            uvicorn.Server(
                uvicorn.Config(
                    "cloud.bot.src.main:app",
                    host=config.HOST,
                    port=config.PORT,
                    reload=False,
                    log_level="info",
                )
            ).serve()
        ]
        if matrix_bot and config.MATRIX_HOMESERVER:
            tasks.append(matrix_bot.start())
            logger.info("[Main] Matrix Bot enabled")
        else:
            logger.info("[Main] Matrix Bot disabled (not configured)")

        await asyncio.gather(*tasks)

    try:
        asyncio.run(run_services())
    except KeyboardInterrupt:
        logger.info("Bot stopped by user")


if __name__ == "__main__":
    main()
