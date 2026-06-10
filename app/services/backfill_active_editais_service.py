from __future__ import annotations

import asyncio
import json
import sys
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.collectors.pncp_search_async_client import AsyncPNCPSearchClient
from app.normalizers.pncp_search_normalizer import normalize_search_payload
from app.repositories.edital_repository import EditalRepository


class BackfillActiveEditaisService:
    def __init__(
        self,
        *,
        page_size: int = 10,
        window_size: int = 1,
    ) -> None:
        self.page_size = page_size
        self.window_size = window_size

    async def run(self, *, start_page: int = 1) -> dict[str, Any]:
        if start_page <= 0:
            raise ValueError(f"'start_page' deve ser maior que zero. Recebido: {start_page}")

        pages_processed = 0
        items_received = 0
        items_processed = 0
        last_non_empty_page: int | None = None

        next_page = start_page

        with EditalRepository() as repo:
            repo.ensure_indexes()

            async with AsyncPNCPSearchClient(default_page_size=self.page_size) as client:
                while True:
                    window_pages = list(range(next_page, next_page + self.window_size))

                    payloads = await asyncio.gather(
                        *[
                            client.fetch_page(
                                page=page,
                                page_size=self.page_size,
                                status="recebendo_proposta",
                                tipos_documento="edital",
                                ordenacao="-data",
                            )
                            for page in window_pages
                        ]
                    )

                    should_stop_after_window = False

                    for current_page, payload in zip(window_pages, payloads):
                        items = payload.get("items", [])

                        if not isinstance(items, list):
                            raise ValueError(
                                f"Payload inválido na página {current_page}: 'items' não é lista."
                            )

                        if not items:
                            should_stop_after_window = True
                            continue

                        last_non_empty_page = current_page
                        pages_processed += 1
                        items_received += len(items)

                        captured_at = datetime.now(UTC)
                        raw_hash = self._build_payload_hash(payload)

                        editais = normalize_search_payload(
                            payload,
                            captured_at=captured_at,
                            raw_hash=raw_hash,
                            raw_file_path=f"api://pncp/search?pagina={current_page}",
                            source="pncp_search",
                        )

                        repo.upsert_many(editais)
                        items_processed += len(editais)

                        if len(items) < self.page_size:
                            should_stop_after_window = True

                    if should_stop_after_window:
                        break

                    next_page += self.window_size

        return {
            "pages_processed": pages_processed,
            "items_received": items_received,
            "items_processed": items_processed,
            "last_non_empty_page": last_non_empty_page,
        }

    def _build_payload_hash(self, payload: dict[str, Any]) -> str:
        serialized = json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        return sha256(serialized.encode("utf-8")).hexdigest()


async def main() -> None:
    service = BackfillActiveEditaisService(
        page_size=10,
        window_size=1,
    )
    result = await service.run(start_page=1)
    print(result)


if __name__ == "__main__":
    asyncio.run(main())
