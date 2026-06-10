from __future__ import annotations

from typing import Protocol


class TextEmbedder(Protocol):
    @property
    def model_name(self) -> str:
        ...

    @property
    def dimensions(self) -> int:
        ...

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        ...

    def embed_query(self, text: str) -> list[float]:
        ...

    def count_tokens(self, texts: list[str]) -> int:
        ...
