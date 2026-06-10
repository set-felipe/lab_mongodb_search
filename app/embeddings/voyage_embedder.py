from __future__ import annotations

from typing import Literal

from app.core.config import settings


VoyageInputType = Literal["document", "query"]


class VoyageEmbedder:
    def __init__(
        self,
        *,
        model_name: str | None = None,
        batch_size: int | None = None,
        output_dimension: int | None = None,
        api_key: str | None = None,
    ) -> None:
        try:
            import voyageai
        except ImportError as exc:
            raise RuntimeError(
                "Dependencia 'voyageai' ausente. Instale com: pip install voyageai"
            ) from exc

        self._model_name = model_name or settings.embedding_model_name
        self._batch_size = batch_size or settings.embedding_batch_size
        self._output_dimension = output_dimension or settings.embedding_output_dimension
        self._client = voyageai.Client(api_key=api_key or settings.voyage_api_key)

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dimensions(self) -> int:
        if self._output_dimension is None:
            raise RuntimeError(
                "Defina EMBEDDING_OUTPUT_DIMENSION para persistir a dimensao do embedding."
            )
        return self._output_dimension

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._embed_batch(texts, input_type="document")

    def embed_query(self, text: str) -> list[float]:
        vectors = self._embed_batch([text], input_type="query")
        return vectors[0]

    def count_tokens(self, texts: list[str]) -> int:
        if not texts:
            return 0

        if settings.embedding_token_count_mode == "approximate":
            return self._count_tokens_approximately(texts)

        try:
            return int(self._client.count_tokens(texts, model=self._model_name))
        except Exception:
            return self._count_tokens_approximately(texts)

    def _count_tokens_approximately(self, texts: list[str]) -> int:
        return sum(len(text.split()) for text in texts)

    def _embed_batch(
        self,
        texts: list[str],
        *,
        input_type: VoyageInputType,
    ) -> list[list[float]]:
        if not texts:
            return []

        vectors: list[list[float]] = []
        for start in range(0, len(texts), self._batch_size):
            batch = texts[start : start + self._batch_size]
            response = self._client.embed(
                batch,
                model=self._model_name,
                input_type=input_type,
                truncation=True,
                output_dimension=self._output_dimension,
            )
            vectors.extend(
                [[float(value) for value in embedding] for embedding in response.embeddings]
            )

        return vectors


_default_embedder: VoyageEmbedder | None = None


def count_voyage_tokens(text: str) -> int:
    global _default_embedder

    if not text:
        return 0

    if _default_embedder is None:
        _default_embedder = VoyageEmbedder()

    return _default_embedder.count_tokens([text])
