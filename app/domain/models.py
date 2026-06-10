from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


@dataclass(frozen=True)
class EditalResumo:
    source: str
    source_record_id: str
    numero_controle_pncp: str

    title: str | None
    description: str | None
    item_url: str | None

    orgao_cnpj: str | None
    orgao_nome: str | None
    municipio_nome: str | None
    uf: str | None

    ano: int | None
    numero_sequencial: int | None

    modalidade_licitacao_nome: str | None
    situacao_nome: str | None

    data_publicacao_pncp: datetime | None
    data_atualizacao_pncp: datetime | None

    valor_global: Decimal | None

    captured_at: datetime
    raw_hash: str
    raw_file_path: str

@dataclass(frozen=True)
class EditalChunk:
    chunk_id: str
    edital_id: str
    chunk_index: int

    chunk_text: str
    chunk_char_count: int
    chunk_word_count: int
    chunk_token_count: int | None

    title: str | None
    orgao_cnpj: str | None
    orgao_nome: str | None
    municipio_nome: str | None
    uf: str | None
    modalidade_licitacao_nome: str | None
    situacao_nome: str | None
    data_publicacao_pncp: datetime | None

    captured_at: datetime


@dataclass(frozen=True)
class EditalSingleChunk:
    chunk_id: str

    chunk_text: str
    chunk_char_count: int
    chunk_word_count: int
    chunk_token_count: int | None

    title: str | None
    orgao_cnpj: str | None
    orgao_nome: str | None
    municipio_nome: str | None
    uf: str | None
    modalidade_licitacao_nome: str | None
    situacao_nome: str | None
    data_publicacao_pncp: datetime | None

    captured_at: datetime
