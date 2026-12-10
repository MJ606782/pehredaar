"""A1: Standalone script to verify one model call through the TrueFoundry gateway."""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import settings
from llm_client import TrueFoundryClient


async def main() -> None:
    if not settings.TRUEFOUNDRY_API_KEY:
        print("ERROR: Set TRUEFOUNDRY_API_KEY in .env first (get it from Adyasha / G1).")
        sys.exit(1)

    client = TrueFoundryClient()
    reply = await client.simple_reply("Say 'Pehredaar gateway ready' in one short sentence.")
    print(f"Model ({settings.PLANNER_MODEL}) reply:\n{reply}")


if __name__ == "__main__":
    asyncio.run(main())
