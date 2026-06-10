from __future__ import annotations

import sys
from pathlib import Path


if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.chunkers.edital_single_chunk_builder import build_single_chunk
from app.repositories.edital_chunk_repository import EditalChunkRepository
from app.repositories.edital_repository import EditalRepository


class BuildEditalChunksFromMongoService:
    def __init__(self) -> None:
        pass

    def run(
        self,
        *,
        read_batch_size: int = 200,
        write_batch_size: int = 200,
        max_documents: int | None = None,
        filters: dict | None = None,
    ) -> dict[str, int]:
        if read_batch_size <= 0:
            raise ValueError("read_batch_size deve ser maior que zero.")

        if write_batch_size <= 0:
            raise ValueError("write_batch_size deve ser maior que zero.")

        visited_editais = 0
        generated_chunks = 0
        skipped_empty = 0

        pending_chunks = []

        with EditalRepository() as edital_repo, EditalChunkRepository() as chunk_repo:
            edital_repo.ensure_indexes()
            chunk_repo.ensure_indexes()

            for edital in edital_repo.iter_all(
                batch_size=read_batch_size,
                filters=filters,
            ):
                if max_documents is not None and visited_editais >= max_documents:
                    break

                visited_editais += 1

                chunk = build_single_chunk(edital)
                if chunk is None:
                    skipped_empty += 1
                    continue

                pending_chunks.append(chunk)

                if len(pending_chunks) >= write_batch_size:
                    chunk_repo.upsert_single_chunks(pending_chunks)
                    generated_chunks += len(pending_chunks)
                    pending_chunks.clear()

            if pending_chunks:
                chunk_repo.upsert_single_chunks(pending_chunks)
                generated_chunks += len(pending_chunks)

        return {
            "visited_editais": visited_editais,
            "generated_chunks": generated_chunks,
            "skipped_empty": skipped_empty,
        }


def main() -> None:
    service = BuildEditalChunksFromMongoService()
    result = service.run()
    print(result)


if __name__ == "__main__":
    main()
