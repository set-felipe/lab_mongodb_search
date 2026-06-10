from __future__ import annotations

from app.domain.models import EditalChunk, EditalResumo
from app.embeddings.voyage_embedder import count_voyage_tokens
from app.normalizers.edital_text_normalizer import build_retrieval_text


def build_edital_chunks(
    edital: EditalResumo,
    *,
    max_words: int = 180,
    overlap_words: int = 30,
) -> list[EditalChunk]:
    if max_words <= 0:
        raise ValueError(f"'max_words' deve ser maior que zero. Recebido: {max_words}")

    if overlap_words < 0:
        raise ValueError(
            f"'overlap_words' não pode ser negativo. Recebido: {overlap_words}"
        )

    if overlap_words >= max_words:
        raise ValueError(
            f"'overlap_words' deve ser menor que 'max_words'. "
            f"Recebido: overlap_words={overlap_words}, max_words={max_words}"
        )

    retrieval_text = build_retrieval_text(edital)
    if not retrieval_text:
        return []

    words = retrieval_text.split()
    if not words:
        return []

    step = max_words - overlap_words
    chunks: list[EditalChunk] = []

    for chunk_index, start in enumerate(range(0, len(words), step)):
        end = start + max_words
        chunk_words = words[start:end]

        if not chunk_words:
            continue

        chunk_text = " ".join(chunk_words)
        chunk_id = f"{edital.source_record_id}#chunk:{chunk_index:04d}"

        chunks.append(
            EditalChunk(
                chunk_id=chunk_id,
                edital_id=edital.source_record_id,
                chunk_index=chunk_index,
                chunk_text=chunk_text,
                chunk_char_count=len(chunk_text),
                chunk_word_count=len(chunk_words),
                chunk_token_count=count_voyage_tokens(chunk_text),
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
        )

        if end >= len(words):
            break

    return chunks
