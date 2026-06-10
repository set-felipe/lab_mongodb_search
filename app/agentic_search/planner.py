from __future__ import annotations

import json
import re
from typing import Any

from pydantic import ValidationError

from app.agentic_search.query_understanding import (
    QueryUnderstandingResult,
    has_semantic_content,
    understand_query,
)
from app.agentic_search.schemas import AggregateSpec, QueryPlan
from app.core.config import settings


AGGREGATE_TERMS = {
    "quantos",
    "quantas",
    "total",
    "soma",
    "média",
    "agrup",
    "ranking",
    "mais",
}


class RuleBasedPlanner:
    def plan(self, question: str | dict[str, Any] | QueryUnderstandingResult, *, limit: int | None = None) -> QueryPlan:
        understanding = self._coerce_understanding(question)
        question = understanding.original_query
        lowered = question.casefold()
        filters = understanding.filters
        remaining_text = understanding.remaining_text
        resolved_limit = limit or settings.agentic_result_limit

        if any(term in lowered for term in AGGREGATE_TERMS):
            group_by = self._infer_group_by(lowered)
            operation = "top_n" if group_by and "mais" in lowered else "count"
            return QueryPlan(
                intent="aggregate_question",
                query_type="aggregate",
                filters=filters,
                aggregate_pipeline=[
                    AggregateSpec(operation=operation, group_by=group_by)
                ],
                limit=resolved_limit,
            )

        exact_terms = self._extract_exact_terms(question)
        exact_terms = list(dict.fromkeys([*understanding.search_terms, *exact_terms]))
        has_structured_filter = bool(filters)
        has_semantic_query = has_semantic_content(remaining_text)

        if exact_terms and has_semantic_query:
            return QueryPlan(
                intent="hybrid_search",
                query_type="hybrid",
                filters=filters,
                semantic_query=remaining_text,
                search_terms=exact_terms,
                limit=resolved_limit,
            )

        if has_structured_filter and has_semantic_query:
            return QueryPlan(
                intent="filtered_semantic_search",
                query_type="vector",
                filters=filters,
                semantic_query=remaining_text,
                limit=resolved_limit,
            )

        if exact_terms:
            return QueryPlan(
                intent="exact_lookup",
                query_type="search",
                filters=filters,
                search_terms=exact_terms,
                limit=resolved_limit,
            )

        if has_structured_filter and not has_semantic_query:
            return QueryPlan(
                intent="filter_only_lookup",
                query_type="filter_only",
                filters=filters,
                search_terms=exact_terms,
                limit=resolved_limit,
            )

        return QueryPlan(
            intent="semantic_search",
            query_type="vector",
            filters=filters,
            semantic_query=remaining_text or question,
            limit=resolved_limit,
        )

    def _coerce_understanding(
        self,
        value: str | dict[str, Any] | QueryUnderstandingResult,
    ) -> QueryUnderstandingResult:
        if isinstance(value, QueryUnderstandingResult):
            return value

        if isinstance(value, dict):
            return QueryUnderstandingResult(
                original_query=str(value.get("original_query", "")),
                normalized_query=str(value.get("normalized_query", "")),
                filters=dict(value.get("filters", {})),
                remaining_text=str(value.get("remaining_text", "")),
                search_terms=list(value.get("search_terms", [])),
            )

        return understand_query(value)

    def _infer_group_by(self, lowered: str) -> str | None:
        if "município" in lowered:
            return "municipio_nome"
        if "órgão" in lowered:
            return "orgao_nome"
        if "modalidade" in lowered:
            return "modalidade_licitacao_nome"
        if "estado" in lowered or "uf" in lowered:
            return "uf"
        return None

    def _extract_exact_terms(self, question: str) -> list[str]:
        terms: list[str] = []
        edital = re.search(r"(edital\s*(?:n[ºo]\.?\s*)?\d+/\d{4})", question, re.I)
        if edital:
            terms.append(edital.group(1))

        quoted = re.findall(r'"([^"]+)"', question)
        terms.extend(quoted)

        return terms


class OpenAIPlanner:
    def __init__(self) -> None:
        self.rule_planner = RuleBasedPlanner()
        self.last_source = "not_called"

    def plan(self, question: str | dict[str, Any] | QueryUnderstandingResult, *, limit: int | None = None) -> QueryPlan:
        understanding = self.rule_planner._coerce_understanding(question)

        if not settings.openai_api_key:
            self.last_source = "rule_fallback_no_openai_key"
            return self.rule_planner.plan(understanding, limit=limit)

        try:
            from openai import OpenAI
        except ImportError:
            self.last_source = "rule_fallback_openai_package_missing"
            return self.rule_planner.plan(understanding, limit=limit)

        client = OpenAI(api_key=settings.openai_api_key)
        prompt = self._build_prompt(understanding=understanding, limit=limit)

        try:
            response = client.chat.completions.create(
                model=settings.openai_planner_model,
                temperature=0,
                max_tokens=300,
                messages=[
                    {"role": "system", "content": "Retorne apenas JSON valido."},
                    {"role": "user", "content": prompt},
                ],
            )
            content = response.choices[0].message.content or "{}"
            data: dict[str, Any] = json.loads(content)
            if limit is not None:
                data["limit"] = limit
            plan = QueryPlan.model_validate(data)
            self.last_source = "openai"
            return self._coerce_semantic_search(plan, understanding)
        except (json.JSONDecodeError, ValidationError, Exception) as exc:
            self.last_source = f"rule_fallback_openai_error:{type(exc).__name__}"
            return self.rule_planner.plan(understanding, limit=limit)

    def _coerce_semantic_search(
        self,
        plan: QueryPlan,
        understanding: QueryUnderstandingResult,
    ) -> QueryPlan:
        exact_terms = self.rule_planner._extract_exact_terms(understanding.original_query)
        exact_terms = list(dict.fromkeys([*understanding.search_terms, *exact_terms]))
        has_filters = bool(understanding.filters)
        has_semantic_text = has_semantic_content(understanding.remaining_text)

        if not has_semantic_text and not exact_terms and plan.query_type in {"search", "vector", "hybrid"}:
            return plan.model_copy(
                update={
                    "intent": "filter_only_lookup",
                    "query_type": "filter_only",
                    "filters": understanding.filters,
                    "semantic_query": "",
                    "search_terms": [],
                }
            )

        if plan.query_type == "search" and not exact_terms and has_semantic_text:
            intent = "filtered_semantic_search" if has_filters else "semantic_search"
            return plan.model_copy(
                update={
                    "intent": intent,
                    "query_type": "vector",
                    "filters": understanding.filters,
                    "semantic_query": plan.semantic_query or understanding.remaining_text,
                    "search_terms": [],
                }
            )

        if plan.query_type == "hybrid" and not exact_terms and has_semantic_text:
            return plan.model_copy(
                update={
                    "intent": "filtered_semantic_search" if has_filters else "semantic_search",
                    "query_type": "vector",
                    "filters": understanding.filters,
                    "semantic_query": plan.semantic_query or understanding.remaining_text,
                    "search_terms": [],
                }
            )

        return plan

    def _build_prompt(self, *, understanding: QueryUnderstandingResult, limit: int | None) -> str:
        return f"""Voce e um Query Planner para MongoDB. Nao responda ao usuario.
Retorne JSON com: intent, query_type, filters, semantic_query, search_terms, aggregate_pipeline, limit.
query_type permitido: aggregate, filter_only, search, vector, hybrid.
Campos permitidos: uf, municipio_nome, orgao_nome, modalidade_licitacao_nome, situacao_nome, data_publicacao_pncp, year.
Operacoes aggregate permitidas: count, group_by, top_n.
Use search apenas para identificadores, nomes especificos ou termos exatos literalmente presentes, como numero de edital, orgao, municipio ou modalidade.
Use vector para temas amplos e semanticos como educacao, saude, tecnologia, instrumentos musicais, merenda escolar, transporte escolar.
Use vector tambem quando houver tema semantico com filtros estruturados, por exemplo educacao em Sao Paulo ou merenda escolar no Parana.
Use hybrid somente quando houver termo textual exato em search_terms junto com tema semantico, combinando Atlas Search textual com Vector Search.
Pergunta original: {understanding.original_query}
Filtros estruturados ja extraidos: {understanding.filters}
Termos exatos ja extraidos: {understanding.search_terms}
Texto semantico restante: {understanding.remaining_text}
Limit: {limit or settings.agentic_result_limit}"""
