from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


QueryType = Literal["aggregate", "filter_only", "search", "vector", "hybrid"]
AggregateOperation = Literal["count", "group_by", "top_n"]


class AggregateSpec(BaseModel):
    operation: AggregateOperation
    group_by: str | None = None
    metric: str | None = None
    sort: Literal["asc", "desc"] = "desc"


class QueryPlan(BaseModel):
    intent: str = "lookup"
    query_type: QueryType = "search"
    filters: dict[str, Any] = Field(default_factory=dict)
    semantic_query: str = ""
    search_terms: list[str] = Field(default_factory=list)
    aggregate_pipeline: list[AggregateSpec] = Field(default_factory=list)
    limit: int = 10


class AgenticSearchRequest(BaseModel):
    question: str
    use_llm_planner: bool = True
    limit: int | None = None


class AgenticSearchResponse(BaseModel):
    question: str
    plan: QueryPlan
    pipeline: list[dict[str, Any]] | None = None
    results: list[dict[str, Any]]
    metadata: dict[str, Any] = Field(default_factory=dict)
