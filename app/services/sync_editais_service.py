from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.collectors.pncp_search_client import PNCPSearchClient
from app.normalizers.pncp_search_normalizer import normalize_search_payload
from app.repositories.edital_repository import EditalRepository


class SyncEditaisService:
    def __init__(self) -> None:
        self.client = PNCPSearchClient()
        self.repository = EditalRepository()

    def run(self, query: str = "") -> dict[str, int]:
        extra_params: dict[str, Any] = {}
        if query:
            extra_params["q"] = query

        payload = self.client.fetch_page(
            page=1,
            page_size=10,
            status="recebendo_proposta",
            tipos_documento="edital",
            ordenacao="-data",
            extra_params=extra_params,
        )

        rows = payload.get("items", [])
        captured_at = datetime.now(UTC)
        raw_hash = self._build_payload_hash(payload)

        normalized = normalize_search_payload(
            payload,
            captured_at=captured_at,
            raw_hash=raw_hash,
            raw_file_path="api://pncp/search?pagina=1",
            source="pncp_search",
        )

        saved = self.repository.upsert_many(normalized)
        return {"fetched": len(rows), "saved": saved}

    def _build_payload_hash(self, payload: dict[str, Any]) -> str:
        serialized = json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        return sha256(serialized.encode("utf-8")).hexdigest()


def main() -> None:
    service = SyncEditaisService()
    result = service.run()
    print(result)


if __name__ == "__main__":
    main()
