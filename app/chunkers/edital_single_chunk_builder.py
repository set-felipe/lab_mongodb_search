from __future__ import annotations

from app.domain.models import EditalResumo, EditalSingleChunk
from app.embeddings.voyage_embedder import count_voyage_tokens
from app.normalizers.edital_text_normalizer import build_single_chunk_text


def build_single_chunk(edital: EditalResumo) -> EditalSingleChunk | None:
    chunk_text = build_single_chunk_text(edital)
    if not chunk_text:
        return None

    words = chunk_text.split()
    token_count = count_voyage_tokens(chunk_text)

    return EditalSingleChunk(
        chunk_id=edital.source_record_id,
        chunk_text=chunk_text,
        chunk_char_count=len(chunk_text),
        chunk_word_count=len(words),
        chunk_token_count=token_count,
        title=edital.title,
        orgao_cnpj=edital.orgao_cnpj,
        orgao_nome=edital.orgao_nome,
        municipio_nome=edital.municipio_nome,
        uf=edital.uf,
        modalidade_licitacao_nome=edital.modalidade_licitacao_nome,
        situacao_nome=edital.situacao_nome,
        data_publicacao_pncp=edital.data_publicacao_pncp,
        captured_at=edital.captured_at,
    )
