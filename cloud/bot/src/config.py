import os


class CloudConfig:
    # Agent WebSocket authentication
    AGENT_API_KEY: str = os.environ.get("AGENT_API_KEY", "")

    # Redis
    REDIS_URL: str = os.environ.get("REDIS_URL", "redis://localhost:6379")

    # LLM (Phase 4)
    LLM_API_KEY: str = os.environ.get("LLM_API_KEY", "")
    LLM_MODEL: str = os.environ.get("LLM_MODEL", "claude-sonnet-4-6")

    # Matrix (Phase 3)
    MATRIX_HOMESERVER: str = os.environ.get("MATRIX_HOMESERVER", "")
    MATRIX_BOT_USER: str = os.environ.get("MATRIX_BOT_USER", "")
    MATRIX_BOT_PASSWORD: str = os.environ.get("MATRIX_BOT_PASSWORD", "")
    MATRIX_ROOM_ID: str = os.environ.get("MATRIX_ROOM_ID", "")

    # Server
    HOST: str = os.environ.get("HOST", "0.0.0.0")
    PORT: int = int(os.environ.get("PORT", "8000"))

    @classmethod
    def validate(cls) -> None:
        if not cls.AGENT_API_KEY:
            raise RuntimeError("AGENT_API_KEY environment variable is required")


config = CloudConfig()
