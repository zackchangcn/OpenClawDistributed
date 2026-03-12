"""Load agent credentials from config.yaml."""
from __future__ import annotations

import os
from pathlib import Path

import yaml
from pydantic import BaseModel, field_validator


class AgentConfig(BaseModel):
    cloud_ws_url: str          # e.g. ws://localhost:8000/ws/agent
    api_key: str
    agent_name: str = "MyPC"
    capabilities: list[str] = ["shell.exec"]
    # Directories the agent is allowed to access
    allowed_dirs: list[str] = []
    # Phase 5: GUI server port
    gui_port: int = 8080

    @field_validator("cloud_ws_url")
    @classmethod
    def must_be_ws(cls, v: str) -> str:
        if not (v.startswith("ws://") or v.startswith("wss://")):
            raise ValueError("cloud_ws_url must start with ws:// or wss://")
        return v


_DEFAULT_CONFIG_PATH = Path(__file__).parent.parent / "config" / "config.yaml"


def load_config(path: str | Path | None = None) -> AgentConfig:
    cfg_path = Path(path) if path else _DEFAULT_CONFIG_PATH
    if not cfg_path.exists():
        raise FileNotFoundError(f"Config not found: {cfg_path}")
    with open(cfg_path) as f:
        data = yaml.safe_load(f)
    return AgentConfig(**data)
