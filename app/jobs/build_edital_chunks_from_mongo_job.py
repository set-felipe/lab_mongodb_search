from __future__ import annotations

import sys
from pathlib import Path


if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.services.build_edital_chunks_from_mongo_service import (
    BuildEditalChunksFromMongoService,
)


def main() -> None:
    service = BuildEditalChunksFromMongoService()

    result = service.run(
        read_batch_size=200,
        write_batch_size=200,
        max_documents=None,   # processa tudo
        filters=None,         # ou {"uf": "SP"} para testar
    )

    print("Projeção de edital_chunks concluída.")
    print(result)


if __name__ == "__main__":
    main()
