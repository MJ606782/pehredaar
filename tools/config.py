"""Configuration loader for Pehredaar tools server."""
from __future__ import annotations

import json
import os
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
TOOLS_DIR = Path(__file__).resolve().parent

load_dotenv(ROOT_DIR / ".env")
load_dotenv(TOOLS_DIR / ".env")


class Settings:
    """Environment settings for the FastMCP tools server."""

    SCOPE_PATH: Path = Path(os.getenv("SCOPE_PATH", str(ROOT_DIR / "scope.yaml")))
    X_GATEWAY_SECRET: str = os.getenv("X_GATEWAY_SECRET", "")
    TARGET_BASE_URL: str = os.getenv(
        "TARGET_BASE_URL", "https://triplite-pehredaar.vercel.app"
    ).rstrip("/")

    SUPABASE_URL: str = os.getenv("SUPABASE_URL", "")
    SUPABASE_SERVICE_KEY: str = os.getenv("SUPABASE_SERVICE_KEY", "")

    # Optional pre-seeded or password-based synthetic test account auth
    TESTER_PASSWORD: str = os.getenv("TESTER_PASSWORD", "")
    TEST_ACCOUNT_TOKENS_RAW: str = os.getenv("TEST_ACCOUNT_TOKENS", "{}")

    GIT_DIFF_BASE: str = os.getenv("GIT_DIFF_BASE", "")
    GIT_DIFF_HEAD: str = os.getenv("GIT_DIFF_HEAD", "HEAD")

    HOST: str = os.getenv("TOOLS_HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", os.getenv("TOOLS_PORT", "8001")))

    @property
    def test_account_tokens(self) -> dict[str, str]:
        try:
            parsed = json.loads(self.TEST_ACCOUNT_TOKENS_RAW or "{}")
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            return {}


settings = Settings()
