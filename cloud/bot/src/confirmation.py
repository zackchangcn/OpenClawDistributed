"""Confirmation flow — handles user confirmation for risky operations."""
from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

logger = logging.getLogger(__name__)

CONFIRM_KEYWORDS = ["confirm", "yes", "y", "execute", "go", "do it", "ok", "okay"]
CANCEL_KEYWORDS = ["cancel", "no", "n", "abort", "stop", "skip"]


@dataclass
class PendingConfirmation:
    plan_id: str
    user_id: str
    room_id: str
    plan_summary: str
    created_at: datetime
    expires_at: datetime


class ConfirmationManager:
    def __init__(self, timeout_seconds: int = 300) -> None:
        self._pending: dict[str, PendingConfirmation] = {}
        self._timeout = timeout_seconds

    def create_confirmation(
        self,
        plan_id: str,
        user_id: str,
        room_id: str,
        plan_summary: str,
    ) -> PendingConfirmation:
        now = datetime.now()
        confirmation = PendingConfirmation(
            plan_id=plan_id,
            user_id=user_id,
            room_id=room_id,
            plan_summary=plan_summary,
            created_at=now,
            expires_at=now + timedelta(seconds=self._timeout),
        )
        self._pending[plan_id] = confirmation
        logger.info("[Confirmation] Created confirmation for plan %s (user: %s)", plan_id, user_id)
        return confirmation

    def check_confirmation(self, plan_id: str, message: str, user_id: str) -> bool | None:
        msg_lower = message.lower().strip()

        if plan_id not in self._pending:
            logger.debug("[Confirmation] No pending confirmation for plan %s", plan_id)
            return None

        confirmation = self._pending[plan_id]

        if datetime.now() > confirmation.expires_at:
            logger.info("[Confirmation] Confirmation for plan %s expired", plan_id)
            del self._pending[plan_id]
            return None

        if confirmation.user_id != user_id:
            logger.debug("[Confirmation] User %s != confirmation user %s", user_id, confirmation.user_id)
            return None

        is_confirm = any(kw in msg_lower for kw in CONFIRM_KEYWORDS)
        is_cancel = any(kw in msg_lower for kw in CANCEL_KEYWORDS)

        if is_confirm:
            logger.info("[Confirmation] Plan %s CONFIRMED by user %s", plan_id, user_id)
            del self._pending[plan_id]
            return True

        if is_cancel:
            logger.info("[Confirmation] Plan %s CANCELLED by user %s", plan_id, user_id)
            del self._pending[plan_id]
            return False

        return None

    def get_pending(self, plan_id: str) -> PendingConfirmation | None:
        return self._pending.get(plan_id)

    def cleanup_expired(self) -> None:
        now = datetime.now()
        expired = [pid for pid, c in self._pending.items() if now > c.expires_at]
        for pid in expired:
            del self._pending[pid]
            logger.info("[Confirmation] Cleaned up expired confirmation for plan %s", pid)
