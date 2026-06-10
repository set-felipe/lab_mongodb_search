from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.agentic_search.executor import AgenticSearchService
from app.core.config import settings


router = APIRouter(prefix="/api", tags=["chat"])
service = AgenticSearchService()
MAX_CONTEXT_DOCS = 6
MAX_CONTEXT_CHARS_PER_DOC = 950


class ChatRequest(BaseModel):
    question: str
    top_k: int = Field(default=5, ge=1, le=25)
    filters: dict[str, Any] = Field(default_factory=dict)


@router.post("/chat")
def chat(request: ChatRequest) -> dict[str, Any]:
    response = service.search(
        question=request.question,
        use_llm_planner=True,
        limit=request.top_k,
    )

    chunks = response.results
    answer, answer_model, answer_source = build_rag_answer(
        question=request.question,
        chunks=chunks,
        query_type=response.plan.query_type,
    )
    metadata = {
        **response.metadata,
        "rag_answer_source": answer_source,
        "rag_answer_model": answer_model,
        "rag_context_docs": min(len(chunks), MAX_CONTEXT_DOCS),
    }

    return {
        "answer": answer,
        "model": answer_model,
        "retrieved_chunks": chunks,
        "plan": response.plan.model_dump(mode="json"),
        "pipeline": response.pipeline,
        "metadata": metadata,
    }


def build_rag_answer(
    *,
    question: str,
    chunks: list[dict[str, Any]],
    query_type: str,
) -> tuple[str, str, str]:
    if not chunks:
        return (
            f"Nao encontrei documentos aderentes para a pergunta usando {query_type}. "
            "Tente ampliar o tema ou remover filtros muito restritivos.",
            "agentic-search-fallback",
            "no_documents",
        )

    context = build_context(chunks)
    fallback_answer = build_fallback_answer(
        question=question,
        chunks=chunks,
        query_type=query_type,
    )

    if not settings.openai_api_key:
        return fallback_answer, "agentic-search-fallback", "fallback_no_openai_key"

    try:
        from openai import OpenAI
    except ImportError:
        return fallback_answer, "agentic-search-fallback", "fallback_openai_package_missing"

    client = OpenAI(api_key=settings.openai_api_key)
    prompt = f"""Pergunta do usuario:
{question}

Tipo de busca executada: {query_type}

Documentos recuperados:
{context}

Responda em portugues do Brasil.
Voce esta no segundo uso de LLM do sistema: o Query Planner ja escolheu e executou a busca; agora sua funcao e sintetizar os documentos recuperados.
Use somente os documentos recuperados.
Faca um resumo objetivo da busca sobre editais e destaque pontos interessantes como objeto, orgao, localidade, modalidade, situacao e aderencia ao tema perguntado.
Quando citar algo relevante, indique o documento como [Doc 1], [Doc 2] etc.
Nao invente valores, prazos, orgaos ou detalhes que nao estejam no contexto.
Se os documentos forem fracos para a pergunta, diga isso claramente e explique a limitacao.
Formato:
Resumo:
Pontos interessantes:
Documentos mais relevantes:"""

    try:
        completion = client.chat.completions.create(
            model=settings.openai_responder_model,
            temperature=0.2,
            max_tokens=650,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Voce e um assistente RAG para editais publicos. "
                        "Responda apenas com base no contexto fornecido e cite os documentos usados."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
        )
        answer = completion.choices[0].message.content or fallback_answer
        return answer.strip(), settings.openai_responder_model, "openai"
    except Exception as exc:
        return fallback_answer, "agentic-search-fallback", f"fallback_openai_error:{type(exc).__name__}"


def build_context(chunks: list[dict[str, Any]]) -> str:
    parts = []
    for index, chunk in enumerate(chunks[:MAX_CONTEXT_DOCS], start=1):
        title = chunk.get("title") or chunk.get("edital_id") or chunk.get("_id") or "Documento"
        orgao = chunk.get("orgao_nome") or "Orgao nao informado"
        municipio = chunk.get("municipio_nome") or ""
        uf = chunk.get("uf") or ""
        local = "/".join(part for part in [municipio, uf] if part)
        modalidade = chunk.get("modalidade_licitacao_nome") or ""
        situacao = chunk.get("situacao_nome") or ""
        score = chunk.get("score")
        text = str(chunk.get("chunk_text") or chunk.get("excerpt") or "")
        text = text[:MAX_CONTEXT_CHARS_PER_DOC]
        parts.append(
            "\n".join(
                [
                    f"[Doc {index}]",
                    f"Titulo: {title}",
                    f"Orgao: {orgao}",
                    f"Local: {local or 'Local nao informado'}",
                    f"Modalidade: {modalidade}",
                    f"Situacao: {situacao}",
                    f"Score: {score}",
                    f"Trecho: {text}",
                ]
            )
        )
    return "\n\n".join(parts)


def build_fallback_answer(
    *,
    question: str,
    chunks: list[dict[str, Any]],
    query_type: str,
) -> str:
    highlights = []
    for index, chunk in enumerate(chunks[:3], start=1):
        title = chunk.get("title") or chunk.get("edital_id") or chunk.get("_id") or "Documento"
        orgao = chunk.get("orgao_nome") or "orgao nao informado"
        uf = chunk.get("uf") or "UF nao informada"
        text = str(chunk.get("chunk_text") or chunk.get("excerpt") or "")
        excerpt = text[:260].strip()
        highlights.append(
            f"- [Doc {index}] {title} ({orgao}, {uf}). {excerpt}"
        )

    return (
        f"Resumo:\n"
        f"Encontrei {len(chunks)} documento(s) para a busca \"{question}\" usando {query_type}. "
        "Os resultados abaixo sao os mais relevantes retornados pelo MongoDB.\n\n"
        "Pontos interessantes:\n"
        + "\n".join(highlights)
        + "\n\nDocumentos mais relevantes:\n"
        + "\n".join(
            f"- [Doc {index}] {chunk.get('title') or chunk.get('edital_id') or chunk.get('_id') or 'Documento'}"
            for index, chunk in enumerate(chunks[:5], start=1)
        )
    )
