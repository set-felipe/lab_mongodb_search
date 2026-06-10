from __future__ import annotations

from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any, Iterable, Iterator

from pymongo import MongoClient, ReplaceOne
from pymongo.collection import Collection
from pymongo.database import Database
from pymongo.errors import PyMongoError

from app.core.config import settings
from app.db.mongo import get_database, get_mongo_client
from app.domain.models import EditalResumo


class EditalRepositoryError(Exception):
    """Erro de persistência de editais no MongoDB."""


class EditalRepository:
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

        resolved = (
            collection_name
            if collection_name is not None
            else settings.mongodb_editais_collection
        )
        self.collection: Collection[dict[str, Any]] = self._database[resolved]

    def ensure_indexes(self) -> None:
        try:
            self.collection.create_index(
                [("source", 1), ("source_record_id", 1)],
                unique=True,
            )
            self.collection.create_index([("source", 1), ("captured_at", -1)])
        except PyMongoError as exc:
            raise EditalRepositoryError(
                f"Falha ao criar índices da collection {self.collection.name!r}: {exc}"
            ) from exc

    def upsert_many(self, rows: list[EditalResumo]) -> int:
        if not rows:
            return 0

        operations: list[ReplaceOne[dict[str, Any]]] = []
        for row in rows:
            doc = self._drop_none_fields(asdict(row))
            filt: dict[str, Any] = {
                "source": doc["source"],
                "source_record_id": doc["source_record_id"],
            }
            operations.append(ReplaceOne(filt, doc, upsert=True))

        try:
            self.collection.bulk_write(operations, ordered=False)
        except PyMongoError as exc:
            raise EditalRepositoryError(
                f"Falha ao persistir editais na collection {self.collection.name!r}: {exc}"
            ) from exc

        return len(rows)

    def iter_all(
        self,
        *,
        batch_size: int = 200,
        filters: dict[str, Any] | None = None,
    ) -> Iterator[EditalResumo]:
        """
        Itera sobre todos os editais, em batches, convertendo documents para EditalResumo.
        """
        query = filters or {}
        last_id: Any | None = None

        while True:
            page_filter = query.copy()
            if last_id is not None:
                page_filter["_id"] = {"$gt": last_id}

            try:
                cursor = (
                    self.collection.find(page_filter)
                    .sort("_id", 1)
                    .limit(batch_size)
                )
                batch = list(cursor)
            except PyMongoError as exc:
                raise EditalRepositoryError(
                    f"Falha ao iterar editais na collection {self.collection.name!r}: {exc}"
                ) from exc

            if not batch:
                break

            last_id = batch[-1]["_id"]

            for doc in batch:
                yield self._from_document(doc)

    def close(self) -> None:
        if self._owns_client and self._client is not None:
            self._client.close()

    def __enter__(self) -> EditalRepository:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def _drop_none_fields(self, value: Any) -> Any:
        if isinstance(value, dict):
            cleaned = {
                key: self._drop_none_fields(item)
                for key, item in value.items()
                if item is not None
            }
            return {
                key: item
                for key, item in cleaned.items()
                if item != {} and item != []
            }

        if isinstance(value, list):
            return [self._drop_none_fields(item) for item in value]

        return value

    def _resolve_captured_at(self, document: dict[str, Any]) -> datetime:
        value = (
            document.get("captured_at")
            or document.get("data_atualizacao_pncp")
            or document.get("data_publicacao_pncp")
        )

        if isinstance(value, datetime):
            return value if value.tzinfo is not None else value.replace(tzinfo=UTC)

        if value:
            try:
                parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
                return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)
            except ValueError:
                pass

        return datetime.now(UTC)

    def _from_document(self, document: dict[str, Any]) -> EditalResumo:
        return EditalResumo(
            source=str(document.get("source", "")),
            source_record_id=str(document.get("source_record_id", "")),
            numero_controle_pncp=str(document.get("numero_controle_pncp", "")),
            title=document.get("title"),
            description=document.get("description"),
            item_url=document.get("item_url"),
            orgao_cnpj=document.get("orgao_cnpj"),
            orgao_nome=document.get("orgao_nome"),
            municipio_nome=document.get("municipio_nome"),
            uf=document.get("uf"),
            ano=document.get("ano"),
            numero_sequencial=document.get("numero_sequencial"),
            modalidade_licitacao_nome=document.get("modalidade_licitacao_nome"),
            situacao_nome=document.get("situacao_nome"),
            data_publicacao_pncp=document.get("data_publicacao_pncp"),
            data_atualizacao_pncp=document.get("data_atualizacao_pncp"),
            valor_global=document.get("valor_global"),
            captured_at=self._resolve_captured_at(document),
            raw_hash=document.get("raw_hash", ""),
            raw_file_path=document.get("raw_file_path", ""),
        )
