from __future__ import annotations

import time
from datetime import date, datetime
from typing import Any

from bson import ObjectId

from app.agentic_search.builders import (
    build_aggregate_pipeline,
    build_filter_pipeline,
    build_hybrid_pipeline,
    build_search_pipeline,
    build_vector_pipeline,
)
from app.agentic_search.planner import OpenAIPlanner, RuleBasedPlanner
from app.agentic_search.query_understanding import understand_query
from app.agentic_search.schemas import AgenticSearchResponse, QueryPlan
from app.agentic_search.validator import validate_plan
from app.core.config import settings
from app.embeddings.voyage_embedder import VoyageEmbedder
from app.repositories.edital_chunk_repository import EditalChunkRepository


class AgenticSearchService:
    def __init__(self) -> None:
        self.rule_planner = RuleBasedPlanner()
        self.llm_planner = OpenAIPlanner()
        self._last_plan_metadata: dict[str, Any] = {}

    def search(
        self,
        *,
        question: str,
        use_llm_planner: bool = True,
        limit: int | None = None,
    ) -> AgenticSearchResponse:
        started_at = time.perf_counter()
        plan = self._get_plan(
            question=question,
            use_llm_planner=use_llm_planner,
            limit=limit,
        )
        safe_plan = validate_plan(plan)

        with EditalChunkRepository() as repo:
            results, pipeline = self._execute(repo=repo, plan=safe_plan)

        metadata = {
            "query_type": safe_plan.query_type,
            "mongodb_only": True,
            "latency_ms": round((time.perf_counter() - started_at) * 1000, 2),
            "result_count": len(results),
            **self._last_plan_metadata,
        }

        return AgenticSearchResponse(
            question=question,
            plan=safe_plan,
            pipeline=pipeline,
            results=results,
            metadata=metadata,
        )

    def plan(
        self,
        *,
        question: str,
        use_llm_planner: bool = True,
        limit: int | None = None,
    ) -> QueryPlan:
        return validate_plan(
            self._get_plan(
                question=question,
                use_llm_planner=use_llm_planner,
                limit=limit,
            )
        )

    def _get_plan(
        self,
        *,
        question: str,
        use_llm_planner: bool,
        limit: int | None,
    ) -> QueryPlan:
        understanding = understand_query(question)
        planner = self.llm_planner if use_llm_planner else self.rule_planner
        plan = planner.plan(understanding, limit=limit)
        self._last_plan_metadata = {
            "planner_requested": "openai" if use_llm_planner else "rule_based",
            "planner_source": self.llm_planner.last_source if use_llm_planner else "rule_based",
        }
        return plan

    def _execute(
        self,
        *,
        repo: EditalChunkRepository,
        plan: QueryPlan,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]] | None]:
        if plan.query_type == "aggregate":
            pipeline = build_aggregate_pipeline(plan)
            return self._serialize_results(list(repo.collection.aggregate(pipeline))), pipeline

        if plan.query_type == "filter_only":
            pipeline = build_filter_pipeline(plan)
            return self._serialize_results(list(repo.collection.aggregate(pipeline))), pipeline

        if plan.query_type == "search":
            pipeline = build_search_pipeline(plan)
            return self._serialize_results(list(repo.collection.aggregate(pipeline))), pipeline

        if plan.query_type == "vector":
            vector = self._embed_query(plan.semantic_query)
            pipeline = build_vector_pipeline(plan, vector)
            return self._serialize_results(list(repo.collection.aggregate(pipeline))), pipeline

        vector = self._embed_query(plan.semantic_query)
        pipeline = build_hybrid_pipeline(plan, vector)
        return self._serialize_results(list(repo.collection.aggregate(pipeline))), pipeline

    def _embed_query(self, text: str) -> list[float]:
        if not settings.voyage_api_key:
            raise RuntimeError("VOYAGE_API_KEY nao configurada para Vector Search.")

        return VoyageEmbedder().embed_query(text)

    def _serialize_results(self, value: Any) -> Any:
        if isinstance(value, list):
            return [self._serialize_results(item) for item in value]
        if isinstance(value, dict):
            return {key: self._serialize_results(item) for key, item in value.items()}
        if isinstance(value, ObjectId):
            return str(value)
        if isinstance(value, (datetime, date)):
            return value.isoformat()
        return value
