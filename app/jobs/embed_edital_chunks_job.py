from __future__ import annotations

import sys
from pathlib import Path


if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.services.embed_edital_chunks_service import EmbedEditalChunksService


def main() -> None:
    service = EmbedEditalChunksService()

    result = service.run(
        read_batch_size=200,
        embed_batch_size=16,
        max_documents=None,
    )

    print("Vetorização concluída.")
    print(result)


if __name__ == "__main__":
    main()
