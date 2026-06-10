from __future__ import annotations

import sys
from pathlib import Path


if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.chunkers.edital_chunker import build_edital_chunks
from app.repositories.edital_chunk_repository import EditalChunkRepository
from app.repositories.edital_repository import EditalRepository


class BuildEditalChunksFromMongoService:
    def __init__(
        self,
        *,
        max_words: int = 180,
        overlap_words: int = 30,
    ) -> None:
        self.max_words = max_words
        self.overlap_words = overlap_words

    def run(
        self,
        *,
        batch_size: int = 200,
        max_documents: int | None = None,
        filters: dict | None = None,
    ) -> dict[str, int]:
        processed_editais = 0
        generated_chunks = 0
        skipped_empty = 0

        with EditalRepository() as edital_repo, EditalChunkRepository() as chunk_repo:
            edital_repo.ensure_indexes()
            chunk_repo.ensure_indexes()

            for edital in edital_repo.iter_all(
                batch_size=batch_size,
                filters=filters,
            ):
                if max_documents is not None and processed_editais >= max_documents:
                    break

                chunks = build_edital_chunks(
                    edital,
                    max_words=self.max_words,
                    overlap_words=self.overlap_words,
                )

                if not chunks:
                    skipped_empty += 1
                    continue

                chunk_repo.replace_chunks_for_edital(chunks)

                processed_editais += 1
                generated_chunks += len(chunks)

        return {
            "processed_editais": processed_editais,
            "generated_chunks": generated_chunks,
            "skipped_empty": skipped_empty,
        }

    def backfill(
        self,
        *,
        batch_size: int = 200,
        max_documents: int | None = None,
        filters: dict | None = None,
    ) -> dict[str, int]:
        """
        Alias para compatibilidade com o job de backfill.
        """
        return self.run(
            batch_size=batch_size,
            max_documents=max_documents,
            filters=filters,
        )


def main() -> None:
    service = BuildEditalChunksFromMongoService()
    result = service.backfill()
    print(result)


if __name__ == "__main__":
    main()
