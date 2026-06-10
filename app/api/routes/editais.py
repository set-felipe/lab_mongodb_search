from fastapi import APIRouter, Query

from app.services.backfill_active_editais_service import BackfillActiveEditaisService
from app.services.sync_editais_service import SyncEditaisService


router = APIRouter(prefix="/editais", tags=["editais"])
service = SyncEditaisService()


@router.post("/sync")
def sync_editais(query: str = Query(default="")) -> dict[str, int]:
    return service.run(query=query)


@router.post("/backfill-active")
async def backfill_active_editais(
    start_page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1),
    window_size: int = Query(default=1, ge=1),
) -> dict:
    backfill_service = BackfillActiveEditaisService(
        page_size=page_size,
        window_size=window_size,
    )
    return await backfill_service.run(start_page=start_page)
