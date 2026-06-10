from __future__ import annotations

import sys
from pathlib import Path


if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.services.sync_editais_service import SyncEditaisService


def run_job(query: str = "") -> dict[str, int]:
    service = SyncEditaisService()
    return service.run(query=query)


def main() -> None:
    print(run_job())


if __name__ == "__main__":
    main()
