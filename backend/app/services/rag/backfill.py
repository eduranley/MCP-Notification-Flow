"""Backfill notification embeddings for historical sent notifications."""

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.db import SessionLocal
from app.services.rag.indexer import backfill_sent_notifications


async def main() -> None:
    session = SessionLocal()
    try:
        count = await backfill_sent_notifications(session)
        print(f"Indexed {count} notification(s)")
    finally:
        session.close()


if __name__ == "__main__":
    asyncio.run(main())
