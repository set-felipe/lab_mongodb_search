from __future__ import annotations

from app.agentic_search.query_understanding import has_semantic_content
from app.agentic_search.normalizers import normalize_filters
from app.agentic_search.schemas import QueryPlan
from app.core.config import settings


ALLOWED_FILTERS = {
    "uf",
    "municipio_nome",
    "orgao_nome",
    "modalidade_licitacao_nome",
    "situacao_nome",
    "data_publicacao_pncp",
    "year",
    "embedding_model",
    "embedding_dimensions",
}

ALLOWED_GROUP_BY = {
    "uf",
    "municipio_nome",
    "orgao_nome",
    "modalidade_licitacao_nome",
    "situacao_nome",
}


def validate_plan(plan: QueryPlan) -> QueryPlan:
    filters = {
        key: value for key, value in plan.filters.items() if key in ALLOWED_FILTERS
    }
    normalized_filters = normalize_filters(filters)

    specs = []
    for spec in plan.aggregate_pipeline:
        if spec.group_by is None or spec.group_by in ALLOWED_GROUP_BY:
            specs.append(spec)

    safe_limit = max(1, min(plan.limit or settings.agentic_result_limit, 25))
    query_type = plan.query_type
    intent = plan.intent
    semantic_query = plan.semantic_query
    search_terms = plan.search_terms
    has_semantic_text = has_semantic_content(semantic_query)

    if query_type == "search" and not search_terms and semantic_query:
        query_type = "vector"
        intent = (
            "filtered_semantic_search"
            if normalized_filters
            else "semantic_search"
        )
        search_terms = []

    if query_type in {"vector", "hybrid"} and not has_semantic_text:
        semantic_query = ""
        if search_terms:
            query_type = "search"
            intent = "exact_lookup"
        else:
            query_type = "filter_only"
            intent = "filter_only_lookup"

    if query_type == "hybrid" and not search_terms and semantic_query:
        query_type = "vector"
        intent = (
            "filtered_semantic_search"
            if normalized_filters
            else "semantic_search"
        )

    return plan.model_copy(
        update={
            "filters": normalized_filters,
            "aggregate_pipeline": specs,
            "limit": safe_limit,
            "query_type": query_type,
            "intent": intent,
            "semantic_query": semantic_query,
            "search_terms": search_terms,
        }
    )
