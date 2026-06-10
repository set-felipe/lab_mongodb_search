from __future__ import annotations

from typing import Any

from app.agentic_search.schemas import QueryPlan
from app.core.config import settings


PROJECT_STAGE = {
    "$project": {
        "title": 1,
        "chunk_text": 1,
        "orgao_nome": 1,
        "municipio_nome": 1,
        "uf": 1,
        "modalidade_licitacao_nome": 1,
        "situacao_nome": 1,
        "data_publicacao_pncp": 1,
        "score": {"$meta": "searchScore"},
    }
}


def build_aggregate_pipeline(plan: QueryPlan) -> list[dict[str, Any]]:
    pipeline: list[dict[str, Any]] = []
    if plan.filters:
        pipeline.append({"$match": plan.filters})

    spec = plan.aggregate_pipeline[0] if plan.aggregate_pipeline else None
    if spec and spec.group_by:
        pipeline.extend(
            [
                {"$group": {"_id": f"${spec.group_by}", "total": {"$sum": 1}}},
                {"$sort": {"total": -1}},
                {"$limit": plan.limit},
            ]
        )
    else:
        pipeline.append({"$count": "total"})

    return pipeline


def build_filter_pipeline(plan: QueryPlan) -> list[dict[str, Any]]:
    pipeline: list[dict[str, Any]] = []
    if plan.filters:
        pipeline.append({"$match": plan.filters})

    pipeline.extend(
        [
            {"$limit": plan.limit},
            {
                "$project": {
                    "title": 1,
                    "chunk_text": 1,
                    "orgao_nome": 1,
                    "municipio_nome": 1,
                    "uf": 1,
                    "modalidade_licitacao_nome": 1,
                    "situacao_nome": 1,
                    "data_publicacao_pncp": 1,
                }
            },
        ]
    )
    return pipeline


def build_search_pipeline(plan: QueryPlan) -> list[dict[str, Any]]:
    terms = plan.search_terms or [plan.semantic_query]
    query = " ".join(term for term in terms if term).strip() or "*"
    pipeline: list[dict[str, Any]] = [
        {
            "$search": {
                "index": settings.agentic_search_index,
                "compound": {
                    "should": [
                        {
                            "text": {
                                "query": query,
                                "path": [
                                    "title",
                                    "chunk_text",
                                    "orgao_nome",
                                    "municipio_nome",
                                    "modalidade_licitacao_nome",
                                ],
                            }
                        }
                    ],
                    "minimumShouldMatch": 1,
                },
            }
        }
    ]
    if plan.filters:
        pipeline.append({"$match": plan.filters})
    pipeline.extend([{"$limit": plan.limit}, PROJECT_STAGE])
    return pipeline


def build_vector_pipeline(
    plan: QueryPlan,
    query_vector: list[float],
) -> list[dict[str, Any]]:
    vector_stage: dict[str, Any] = {
        "index": settings.agentic_vector_index,
        "path": "embedding",
        "queryVector": query_vector,
        "numCandidates": max(plan.limit * 20, 100),
        "limit": plan.limit,
    }
    if plan.filters:
        vector_stage["filter"] = plan.filters

    return [
        {"$vectorSearch": vector_stage},
        {
            "$project": {
                **PROJECT_STAGE["$project"],
                "score": {"$meta": "vectorSearchScore"},
            }
        },
    ]


def build_hybrid_pipeline(
    plan: QueryPlan,
    query_vector: list[float],
) -> list[dict[str, Any]]:
    terms = plan.search_terms or [plan.semantic_query]
    query = " ".join(term for term in terms if term).strip() or "*"
    search_pipeline: list[dict[str, Any]] = [
        {
            "$search": {
                "index": settings.agentic_search_index,
                "compound": {
                    "should": [
                        {
                            "text": {
                                "query": query,
                                "path": [
                                    "title",
                                    "chunk_text",
                                    "orgao_nome",
                                    "municipio_nome",
                                    "modalidade_licitacao_nome",
                                ],
                            }
                        }
                    ],
                    "minimumShouldMatch": 1,
                },
            }
        }
    ]
    vector_stage: dict[str, Any] = {
        "index": settings.agentic_vector_index,
        "path": "embedding",
        "queryVector": query_vector,
        "numCandidates": max(plan.limit * 20, 100),
        "limit": plan.limit,
    }
    if plan.filters:
        vector_stage["filter"] = plan.filters
        search_pipeline.append({"$match": plan.filters})
    search_pipeline.append({"$limit": plan.limit})

    return [
        {
            "$rankFusion": {
                "input": {
                    "pipelines": {
                        "textSearch": search_pipeline,
                        "vectorSearch": [{"$vectorSearch": vector_stage}],
                    }
                },
                "combination": {
                    "weights": {
                        "textSearch": 0.45,
                        "vectorSearch": 0.55,
                    }
                },
            }
        },
        {"$limit": plan.limit},
        {
            "$project": {
                "title": 1,
                "chunk_text": 1,
                "orgao_nome": 1,
                "municipio_nome": 1,
                "uf": 1,
                "modalidade_licitacao_nome": 1,
                "situacao_nome": 1,
                "data_publicacao_pncp": 1,
                "score": {"$meta": "score"},
            }
        },
    ]
