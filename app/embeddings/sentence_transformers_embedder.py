from __future__ import annotations

from sentence_transformers import SentenceTransformer

from app.core.config import settings


class SentenceTransformersEmbedder:
    def __init__(
        self,
        *,
        model_name: str | None = None,
        device: str | None = None,
        batch_size: int | None = None,
        normalize_embeddings: bool | None = None,
        document_prefix: str | None = None,
        query_prefix: str | None = None,
    ) -> None:
        self._model_name = model_name or settings.embedding_model_name
        self._device = device or settings.embedding_device
        self._batch_size = batch_size or settings.embedding_batch_size
        self._normalize_embeddings = (
            normalize_embeddings
            if normalize_embeddings is not None
            else settings.embedding_normalize
        )
        self._document_prefix = (
            document_prefix
            if document_prefix is not None
            else settings.embedding_document_prefix
        )
        self._query_prefix = (
            query_prefix
            if query_prefix is not None
            else settings.embedding_query_prefix
        )

        self._model = SentenceTransformer(
            self._model_name,
            device=self._device,
        )

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dimensions(self) -> int:
        dim = self._model.get_sentence_embedding_dimension()
        if dim is None:
            raise RuntimeError(
                f"Não foi possível determinar as dimensões do modelo {self._model_name!r}."
            )
        return int(dim)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        prepared = [self._prepare_document_text(text) for text in texts]
        vectors = self._model.encode(
            prepared,
            batch_size=self._batch_size,
            convert_to_numpy=True,
            normalize_embeddings=self._normalize_embeddings,
            show_progress_bar=False,
        )
        return [[float(value) for value in row] for row in vectors]

    def embed_query(self, text: str) -> list[float]:
        prepared = self._prepare_query_text(text)
        vector = self._model.encode(
            prepared,
            convert_to_numpy=True,
            normalize_embeddings=self._normalize_embeddings,
            show_progress_bar=False,
        )
        return [float(value) for value in vector]

    def count_tokens(self, texts: list[str]) -> int:
        return sum(len(text.split()) for text in texts)

    def _prepare_document_text(self, text: str) -> str:
        text = text.strip()
        if not text:
            return text
        return f"{self._document_prefix}{text}" if self._document_prefix else text

    def _prepare_query_text(self, text: str) -> str:
        text = text.strip()
        if not text:
            return text
        return f"{self._query_prefix}{text}" if self._query_prefix else text
