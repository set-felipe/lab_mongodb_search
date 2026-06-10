from __future__ import annotations

from fastapi import APIRouter

from app.agentic_search.executor import AgenticSearchService
from app.agentic_search.schemas import AgenticSearchRequest, AgenticSearchResponse, QueryPlan


router = APIRouter(prefix="/agentic-search", tags=["agentic-search"])
service = AgenticSearchService()


@router.post("/plan")
def plan_search(request: AgenticSearchRequest) -> QueryPlan:
    return service.plan(
        question=request.question,
        use_llm_planner=request.use_llm_planner,
        limit=request.limit,
    )


@router.post("/search")
def search(request: AgenticSearchRequest) -> AgenticSearchResponse:
    return service.search(
        question=request.question,
        use_llm_planner=request.use_llm_planner,
        limit=request.limit,
    )
