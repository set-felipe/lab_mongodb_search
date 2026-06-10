from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId
from pymongo import MongoClient
from pymongo.collection import Collection
from pymongo.database import Database
from pymongo.errors import PyMongoError

from app.core.config import settings
from app.db.mongo import get_database, get_mongo_client


class RawCaptureRepositoryError(Exception):
    """Erro de persistência da captura bruta no MongoDB."""


@dataclass(frozen=True)
class RawCaptureSaved:
    capture_id: str
    source: str
    endpoint: str
    page: int | None
    http_status: int
    captured_at: datetime
    raw_hash: str
    item_count: int | None


class RawCaptureRepository:
    def __init__(
        self,
        *,
        database: Database | None = None,
        client: MongoClient | None = None,
        collection_name: str | None = None,
    ) -> None:
        if database is not None:
            self._client = client
            self._database = database
            self._owns_client = False
        else:
            self._client = client if client is not None else get_mongo_client()
            self._database = get_database(self._client)
            self._owns_client = client is None

        resolved_collection_name = (
            collection_name
            if collection_name is not None
            else settings.mongodb_raw_captures_collection
        )

        self.collection: Collection[dict[str, Any]] = self._database[
            resolved_collection_name
        ]

    def ensure_indexes(self) -> None:
        try:
            self.collection.create_index([("source", 1), ("captured_at", -1)])
            self.collection.create_index("raw_hash")
            self.collection.create_index([("source", 1), ("page", 1), ("captured_at", -1)])
        except PyMongoError as exc:
            raise RawCaptureRepositoryError(
                f"Falha ao criar índices da collection {self.collection.name!r}: {exc}"
            ) from exc

    def save_capture(
        self,
        *,
        payload: dict[str, Any],
        source: str,
        endpoint: str,
        params: dict[str, Any],
        http_status: int,
        page: int | None = None,
    ) -> RawCaptureSaved:
        if not isinstance(payload, dict):
            raise ValueError(
                f"'payload' deve ser dict. Recebido: {type(payload).__name__}"
            )

        if not endpoint.strip():
            raise ValueError("'endpoint' não pode ser vazio.")

        if page is not None and page <= 0:
            raise ValueError(f"'page' deve ser maior que zero. Recebido: {page}")

        if http_status <= 0:
            raise ValueError(
                f"'http_status' deve ser maior que zero. Recebido: {http_status}"
            )

        normalized_source = self._normalize_source_name(source)
        captured_at = datetime.now(UTC)
        raw_hash = self._build_raw_hash(payload)
        item_count = self._extract_item_count(payload)

        document = {
            "source": normalized_source,
            "endpoint": endpoint,
            "params": self._clean_mapping(params),
            "page": page,
            "http_status": http_status,
            "captured_at": captured_at,
            "raw_hash": raw_hash,
            "item_count": item_count,
            "payload": payload,
        }

        try:
            result = self.collection.insert_one(document)
        except PyMongoError as exc:
            raise RawCaptureRepositoryError(
                f"Falha ao inserir captura bruta na collection {self.collection.name!r}: {exc}"
            ) from exc

        return RawCaptureSaved(
            capture_id=str(result.inserted_id),
            source=normalized_source,
            endpoint=endpoint,
            page=page,
            http_status=http_status,
            captured_at=captured_at,
            raw_hash=raw_hash,
            item_count=item_count,
        )

    def get_by_id(self, capture_id: str) -> dict[str, Any] | None:
        object_id = self._parse_object_id(capture_id)

        try:
            return self.collection.find_one({"_id": object_id})
        except PyMongoError as exc:
            raise RawCaptureRepositoryError(
                f"Falha ao buscar captura por id={capture_id!r}: {exc}"
            ) from exc

    def get_latest_by_source(self, source: str) -> dict[str, Any] | None:
        normalized_source = self._normalize_source_name(source)

        try:
            return self.collection.find_one(
                {"source": normalized_source},
                sort=[("captured_at", -1)],
            )
        except PyMongoError as exc:
            raise RawCaptureRepositoryError(
                f"Falha ao buscar última captura da fonte {normalized_source!r}: {exc}"
            ) from exc

    def count_by_source(self, source: str) -> int:
        normalized_source = self._normalize_source_name(source)

        try:
            return self.collection.count_documents({"source": normalized_source})
        except PyMongoError as exc:
            raise RawCaptureRepositoryError(
                f"Falha ao contar capturas da fonte {normalized_source!r}: {exc}"
            ) from exc

    def close(self) -> None:
        if self._owns_client and self._client is not None:
            self._client.close()

    def __enter__(self) -> "RawCaptureRepository":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def _build_raw_hash(self, payload: dict[str, Any]) -> str:
        serialized = json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        return sha256(serialized.encode("utf-8")).hexdigest()

    def _extract_item_count(self, payload: dict[str, Any]) -> int | None:
        items = payload.get("items")

        if isinstance(items, list):
            return len(items)

        return None

    def _clean_mapping(self, data: dict[str, Any]) -> dict[str, Any]:
        return {
            key: value
            for key, value in data.items()
            if value is not None and value != ""
        }

    def _normalize_source_name(self, source: str) -> str:
        cleaned = source.strip().lower()

        if not cleaned:
            raise ValueError("'source' não pode ser vazio.")

        cleaned = re.sub(r"[^a-z0-9_-]+", "_", cleaned)
        cleaned = cleaned.strip("_")

        if not cleaned:
            raise ValueError("'source' ficou inválido após normalização.")

        return cleaned

    def _parse_object_id(self, value: str) -> ObjectId:
        try:
            return ObjectId(value)
        except (InvalidId, TypeError) as exc:
            raise ValueError(f"ObjectId inválido: {value!r}") from exc