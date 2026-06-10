from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path


if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.embeddings.voyage_embedder import VoyageEmbedder
from app.domain.models import EditalChunk
from app.repositories.edital_chunk_repository import (
    ChunkEmbeddingUpdate,
    EditalChunkRepository,
)


class EmbedEditalChunksService:
    def __init__(self) -> None:
        self.embedder = VoyageEmbedder()

    def run(
        self,
        *,
        read_batch_size: int = 200,
        embed_batch_size: int = 32,
        max_documents: int | None = None,
    ) -> dict[str, int | str | list[str]]:
        if read_batch_size <= 0:
            raise ValueError("read_batch_size deve ser maior que zero.")

        if embed_batch_size <= 0:
            raise ValueError("embed_batch_size deve ser maior que zero.")

        visited = 0
        embedded = 0
        failed_chunk_ids: set[str] = set()

        with EditalChunkRepository() as repo:
            repo.ensure_indexes()

            while True:
                batch_limit = read_batch_size
                if max_documents is not None:
                    remaining = max_documents - visited
                    if remaining <= 0:
                        break
                    batch_limit = min(batch_limit, remaining)

                chunks = repo.list_pending_embeddings(
                    limit=batch_limit,
                    exclude_ids=failed_chunk_ids,
                )
                if not chunks:
                    break

                visited += len(chunks)
                for start in range(0, len(chunks), embed_batch_size):
                    embedded += self._flush_resilient(
                        repo,
                        chunks[start:start + embed_batch_size],
                        failed_chunk_ids,
                    )

        return {
            "visited_chunks": visited,
            "embedded_chunks": embedded,
            "failed_chunks": len(failed_chunk_ids),
            "failed_chunk_ids": sorted(failed_chunk_ids),
            "embedding_model": self.embedder.model_name,
            "embedding_dimensions": self.embedder.dimensions,
        }

    def _flush_resilient(
        self,
        repo: EditalChunkRepository,
        chunks: list[EditalChunk],
        failed_chunk_ids: set[str],
    ) -> int:
        try:
            return self._flush(repo, chunks)
        except Exception as batch_error:
            print(
                "Falha ao embeddar batch; tentando chunk por chunk. "
                f"Erro: {type(batch_error).__name__}: {batch_error}"
            )

        embedded = 0
        for chunk in chunks:
            try:
                embedded += self._flush(repo, [chunk])
            except Exception as chunk_error:
                failed_chunk_ids.add(chunk.chunk_id)
                print(
                    f"Chunk sem embedding nesta execucao: {chunk.chunk_id}. "
                    f"Erro: {type(chunk_error).__name__}: {chunk_error}"
                )

        return embedded

    def _flush(self, repo: EditalChunkRepository, chunks: list[EditalChunk]) -> int:
        if not chunks:
            return 0

        texts = [chunk.chunk_text for chunk in chunks]
        vectors = self.embedder.embed_documents(texts)
        now = datetime.now(UTC)

        updates = [
            ChunkEmbeddingUpdate(
                chunk_id=chunk.chunk_id,
                embedding=vector,
                embedding_model=self.embedder.model_name,
                embedding_dimensions=self.embedder.dimensions,
                embedding_created_at=now,
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]

        repo.set_embeddings(updates)
        return len(updates)


def main() -> None:
    service = EmbedEditalChunksService()
    result = service.run()
    print(result)


if __name__ == "__main__":
    main()
