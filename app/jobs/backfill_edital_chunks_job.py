from __future__ import annotations

import sys
from pathlib import Path


if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.services.build_edital_chunks_service import BuildEditalChunksFromMongoService


def main() -> None:
    service = BuildEditalChunksFromMongoService(
        max_words=180,
        overlap_words=30,
    )

    result = service.backfill(
        batch_size=50,
        max_documents=200,
    )

    print("Backfill de chunks concluído.")
    print(result)


if __name__ == "__main__":
    main()
