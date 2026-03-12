from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field

from .message_types import MsgType
from .task_types import TaskType


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _uuid() -> str:
    return str(uuid.uuid4())


# ── Base message wrapper ──────────────────────────────────────────────────────

class BaseMessage(BaseModel):
    msg_id: str = Field(default_factory=_uuid)
    msg_type: MsgType
    timestamp: datetime = Field(default_factory=_now)
    payload: dict[str, Any] = Field(default_factory=dict)

    def to_json(self) -> str:
        return self.model_dump_json()

    @classmethod
    def from_json(cls, data: str | bytes) -> "BaseMessage":
        return cls.model_validate_json(data)


# ── Payload models ────────────────────────────────────────────────────────────

class RegisterPayload(BaseModel):
    api_key: str
    agent_name: str
    capabilities: list[str] = Field(default_factory=list)


class RegisterAckPayload(BaseModel):
    success: bool
    message: str = ""


class HeartbeatPayload(BaseModel):
    cpu_percent: float
    mem_percent: float
    disk_free_gb: float


class HeartbeatAckPayload(BaseModel):
    server_time: datetime = Field(default_factory=_now)


class TaskAssignPayload(BaseModel):
    task_id: str = Field(default_factory=_uuid)
    task_type: TaskType
    params: dict[str, Any] = Field(default_factory=dict)
    timeout_s: int = 300
    description: str = ""


class TaskAcceptedPayload(BaseModel):
    task_id: str


class TaskProgressPayload(BaseModel):
    task_id: str
    progress: int  # 0–100
    message: str = ""


class TaskResultPayload(BaseModel):
    task_id: str
    success: bool
    output: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


class TaskErrorPayload(BaseModel):
    task_id: str
    error: str


class TaskCancelPayload(BaseModel):
    task_id: str


# ── Plan structures (Phase 4) ─────────────────────────────────────────────────

class PlanStep(BaseModel):
    step_id: int
    task_type: TaskType
    params: dict[str, Any] = Field(default_factory=dict)
    description: str = ""
    depends_on: list[int] = Field(default_factory=list)


class Plan(BaseModel):
    plan_id: str = Field(default_factory=_uuid)
    intent: str
    confirm_required: bool = False
    steps: list[PlanStep] = Field(default_factory=list)


# ── Helper: build a BaseMessage from a typed payload ─────────────────────────

_PAYLOAD_TO_MSGTYPE: dict[type, MsgType] = {
    RegisterPayload: MsgType.REGISTER,
    RegisterAckPayload: MsgType.REGISTER_ACK,
    HeartbeatPayload: MsgType.HEARTBEAT,
    HeartbeatAckPayload: MsgType.HEARTBEAT_ACK,
    TaskAssignPayload: MsgType.TASK_ASSIGN,
    TaskAcceptedPayload: MsgType.TASK_ACCEPTED,
    TaskProgressPayload: MsgType.TASK_PROGRESS,
    TaskResultPayload: MsgType.TASK_RESULT,
    TaskErrorPayload: MsgType.TASK_ERROR,
    TaskCancelPayload: MsgType.TASK_CANCEL,
}


def make_message(payload: BaseModel) -> BaseMessage:
    msg_type = _PAYLOAD_TO_MSGTYPE[type(payload)]
    return BaseMessage(
        msg_type=msg_type,
        payload=payload.model_dump(),
    )
