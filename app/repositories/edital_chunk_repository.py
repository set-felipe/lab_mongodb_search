from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Iterable

from pymongo import MongoClient, ReplaceOne, UpdateOne
from pymongo.collection import Collection
from pymongo.database import Database
from pymongo.errors import BulkWriteError, PyMongoError

from app.core.config import settings
from app.db.mongo import get_database, get_mongo_client
from app.domain.models import EditalChunk, EditalSingleChunk

class EditalChunkRepositoryError(Exception):
    """Erro de persistência ou leitura da collection de chunks."""


@dataclass(frozen=True)
class ChunkUpsertResult:
    processed_count: int
    matched_count: int
    modified_count: int
    upserted_count: int


@dataclass(frozen=True)
class ChunkEmbeddingUpdate:
    chunk_id: str
    embedding: list[float]
    embedding_model: str
    embedding_dimensions: int
    embedding_created_at: datetime


class EditalChunkRepository:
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
            else settings.mongodb_edital_chunks_collection
        )

        self.collection: Collection[dict[str, Any]] = self._database[
            resolved_collection_name
        ]

    def ensure_indexes(self) -> None:
        try:
            self.collection.create_index("source")
            self.collection.create_index("orgao_cnpj")
            self.collection.create_index("uf")
            self.collection.create_index("situacao_nome")
            self.collection.create_index("modalidade_licitacao_nome")
            self.collection.create_index([("data_publicacao_pncp", -1)])
            self.collection.create_index([("captured_at", -1)])
        except PyMongoError as exc:
            raise EditalChunkRepositoryError(
                f"Falha ao criar índices da collection {self.collection.name!r}: {exc}"
            ) from exc

    def upsert_one(self, chunk: EditalChunk) -> None:
        document = self._to_document(chunk)

        try:
            self.collection.replace_one(
                {"_id": chunk.chunk_id},
                document,
                upsert=True,
            )
        except PyMongoError as exc:
            raise EditalChunkRepositoryError(
                f"Falha ao fazer upsert do chunk {chunk.chunk_id!r}: {exc}"
            ) from exc

    def upsert_many(self, chunks: Iterable[EditalChunk]) -> ChunkUpsertResult:
        chunk_list = list(chunks)
        if not chunk_list:
            return ChunkUpsertResult(
                processed_count=0,
                matched_count=0,
                modified_count=0,
                upserted_count=0,
            )

        operations = [
            ReplaceOne(
                {"_id": chunk.chunk_id},
                self._to_document(chunk),
                upsert=True,
            )
            for chunk in chunk_list
        ]

        try:
            result = self.collection.bulk_write(operations, ordered=False)
        except BulkWriteError as exc:
            raise EditalChunkRepositoryError(
                f"Falha em bulk_write na collection {self.collection.name!r}: {exc.details}"
            ) from exc
        except PyMongoError as exc:
            raise EditalChunkRepositoryError(
                f"Falha ao fazer bulk upsert dos chunks: {exc}"
            ) from exc

        return ChunkUpsertResult(
            processed_count=len(chunk_list),
            matched_count=result.matched_count,
            modified_count=result.modified_count,
            upserted_count=result.upserted_count,
        )

    def replace_chunks_for_edital(self, chunks: Iterable[EditalChunk]) -> ChunkUpsertResult:
        chunk_list = list(chunks)
        if not chunk_list:
            return ChunkUpsertResult(
                processed_count=0,
                matched_count=0,
                modified_count=0,
                upserted_count=0,
            )

        edital_id = chunk_list[0].edital_id

        try:
            self.collection.delete_many({"edital_id": edital_id})
        except PyMongoError as exc:
            raise EditalChunkRepositoryError(
                f"Falha ao remover chunks antigos do edital {edital_id!r}: {exc}"
            ) from exc

        return self.upsert_many(chunk_list)

    def upsert_single_chunks(self, chunks: Iterable[EditalSingleChunk]) -> ChunkUpsertResult:
        """
        Upsert de chunks únicos por edital (EditalSingleChunk), usando chunk_id como _id.
        """
        chunk_list = list(chunks)
        if not chunk_list:
            return ChunkUpsertResult(
                processed_count=0,
                matched_count=0,
                modified_count=0,
                upserted_count=0,
            )

        operations = []
        for chunk in chunk_list:
            document: dict[str, Any] = {
                "_id": chunk.chunk_id,
                "chunk_text": chunk.chunk_text,
                "chunk_char_count": chunk.chunk_char_count,
                "chunk_word_count": chunk.chunk_word_count,
                "chunk_token_count": chunk.chunk_token_count,
                "title": chunk.title,
                "orgao_cnpj": chunk.orgao_cnpj,
                "orgao_nome": chunk.orgao_nome,
                "municipio_nome": chunk.municipio_nome,
                "uf": chunk.uf,
                "modalidade_licitacao_nome": chunk.modalidade_licitacao_nome,
                "situacao_nome": chunk.situacao_nome,
                "data_publicacao_pncp": chunk.data_publicacao_pncp,
                "captured_at": chunk.captured_at,
            }

            operations.append(
                ReplaceOne(
                    {"_id": chunk.chunk_id},
                    self._drop_none_fields(document),
                    upsert=True,
                )
            )

        try:
            result = self.collection.bulk_write(operations, ordered=False)
        except BulkWriteError as exc:
            raise EditalChunkRepositoryError(
                f"Falha em bulk_write na collection {self.collection.name!r}: {exc.details}"
            ) from exc
        except PyMongoError as exc:
            raise EditalChunkRepositoryError(
                f"Falha ao fazer bulk upsert de EditalSingleChunk: {exc}"
            ) from exc

        return ChunkUpsertResult(
            processed_count=len(chunk_list),
            matched_count=result.matched_count,
            modified_count=result.modified_count,
            upserted_count=result.upserted_count,
        )

    def iter_pending_embeddings(
        self,
        *,
        batch_size: int = 200,
        embedding_model: str | None = None,
    ) -> Iterable[EditalChunk]:
        del embedding_model
        if batch_size <= 0:
            raise ValueError(
                f"'batch_size' deve ser maior que zero. Recebido: {batch_size}"
            )

        query = {"embedding": {"$exists": False}}

        try:
            cursor = (
                self.collection.find(query).sort("_id", 1).batch_size(batch_size)
            )
        except PyMongoError as exc:
            raise EditalChunkRepositoryError(
                f"Falha ao criar cursor de chunks pendentes: {exc}"
            ) from exc

        for document in cursor:
            yield self._from_document(document)

    def list_pending_embeddings(
        self,
        *,
        limit: int = 200,
        exclude_ids: Iterable[str] | None = None,
    ) -> list[EditalChunk]:
        if limit <= 0:
            raise ValueError(f"'limit' deve ser maior que zero. Recebido: {limit}")

        query = {"embedding": {"$exists": False}}
        excluded = list(exclude_ids or [])
        if excluded:
            query["_id"] = {"$nin": excluded}

        try:
            cursor = (
                self.collection.find(query)
                .sort("_id", 1)
                .limit(limit)
            )
            return [self._from_document(document) for document in cursor]
        except PyMongoError as exc:
            raise EditalChunkRepositoryError(
                f"Falha ao listar chunks sem embedding: {exc}"
            ) from exc

    def set_embeddings(self, updates: Iterable[ChunkEmbeddingUpdate]) -> None:
        update_list = list(updates)
        if not update_list:
            return

        operations = [
            UpdateOne(
                {"_id": u.chunk_id},
                {
                    "$set": {
                        "embedding": u.embedding,
                        "embedding_model": u.embedding_model,
                        "embedding_dimensions": u.embedding_dimensions,
                        "embedding_created_at": u.embedding_created_at,
                    }
                },
            )
            for u in update_list
        ]

        try:
            self.collection.bulk_write(operations, ordered=False)
        except BulkWriteError as exc:
            raise EditalChunkRepositoryError(
                f"Falha em bulk_write ao gravar embeddings: {exc.details}"
            ) from exc
        except PyMongoError as exc:
            raise EditalChunkRepositoryError(
                f"Falha ao gravar embeddings na collection {self.collection.name!r}: {exc}"
            ) from exc

    def get_by_id(self, chunk_id: str) -> EditalChunk | None:
        try:
            document = self.collection.find_one({"_id": chunk_id})
        except PyMongoError as exc:
            raise EditalChunkRepositoryError(
                f"Falha ao buscar chunk por id={chunk_id!r}: {exc}"
            ) from exc

        if document is None:
            return None

        return self._from_document(document)

    def count_documents(self) -> int:
        try:
            return self.collection.count_documents({})
        except PyMongoError as exc:
            raise EditalChunkRepositoryError(
                f"Falha ao contar documentos da collection {self.collection.name!r}: {exc}"
            ) from exc

    def close(self) -> None:
        if self._owns_client and self._client is not None:
            self._client.close()

    def __enter__(self) -> "EditalChunkRepository":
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

    def _to_document(self, chunk: EditalChunk) -> dict[str, Any]:
        return {
            "_id": chunk.chunk_id,
            "edital_id": chunk.edital_id,
            "chunk_index": chunk.chunk_index,
            "chunk_text": chunk.chunk_text,
            "chunk_char_count": chunk.chunk_char_count,
            "chunk_word_count": chunk.chunk_word_count,
            "chunk_token_count": chunk.chunk_token_count,
            "title": chunk.title,
            "orgao_cnpj": chunk.orgao_cnpj,
            "orgao_nome": chunk.orgao_nome,
            "municipio_nome": chunk.municipio_nome,
            "uf": chunk.uf,
            "modalidade_licitacao_nome": chunk.modalidade_licitacao_nome,
            "situacao_nome": chunk.situacao_nome,
            "data_publicacao_pncp": chunk.data_publicacao_pncp,
            "captured_at": chunk.captured_at,
        }

    def _from_document(self, document: dict[str, Any]) -> EditalChunk:
        return EditalChunk(
            chunk_id=str(document["_id"]),
            edital_id=str(document.get("edital_id", "")),
            chunk_index=int(document.get("chunk_index", 0)),
            chunk_text=str(document["chunk_text"]),
            chunk_char_count=int(document["chunk_char_count"]),
            chunk_word_count=int(document["chunk_word_count"]),
            chunk_token_count=(
                int(document["chunk_token_count"])
                if document.get("chunk_token_count") is not None
                else None
            ),
            title=document.get("title"),
            orgao_cnpj=document.get("orgao_cnpj"),
            orgao_nome=document.get("orgao_nome"),
            municipio_nome=document.get("municipio_nome"),
            uf=document.get("uf"),
            modalidade_licitacao_nome=document.get("modalidade_licitacao_nome"),
            situacao_nome=document.get("situacao_nome"),
            data_publicacao_pncp=document.get("data_publicacao_pncp"),
            captured_at=document["captured_at"],
        )
