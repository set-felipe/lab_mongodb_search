from __future__ import annotations

import asyncio
import sys
from pathlib import Path


if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.services.backfill_active_editais_service import BackfillActiveEditaisService


async def main() -> None:
    service = BackfillActiveEditaisService(
        page_size=10,
        window_size=1,
    )

    result = await service.run(start_page=1)
    print(result)


if __name__ == "__main__":
    asyncio.run(main())
