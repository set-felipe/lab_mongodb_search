from __future__ import annotations

import sys
from pathlib import Path


if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.collectors.pncp_search_client import PNCPSearchClient
from app.repositories.raw_capture_repository import (
    RawCaptureRepository,
    RawCaptureRepositoryError,
)


def main() -> None:
    page = 1
    page_size = 10

    params = {
        "tipos_documento": "edital",
        "ordenacao": "-data",
        "pagina": page,
        "tam_pagina": page_size,
        "status": "recebendo_proposta",
    }

    try:
        with PNCPSearchClient() as client:
            payload = client.fetch_page(
                page=page,
                page_size=page_size,
                status="recebendo_proposta",
                tipos_documento="edital",
                ordenacao="-data",
            )

        with RawCaptureRepository() as repo:
            repo.ensure_indexes()

            saved = repo.save_capture(
                payload=payload,
                source="pncp_search",
                endpoint="https://pncp.gov.br/api/search/",
                params=params,
                http_status=200,
                page=page,
            )

            loaded = repo.get_by_id(saved.capture_id)

        print("Captura salva com sucesso.")
        print(f"capture_id: {saved.capture_id}")
        print(f"raw_hash: {saved.raw_hash}")
        print(f"item_count: {saved.item_count}")
        print(f"captured_at: {saved.captured_at.isoformat()}")

        if loaded is None:
            raise SystemExit("Falha: documento não foi encontrado após gravação.")

        print("Leitura de volta do Mongo OK.")
        print(f"_id carregado: {loaded['_id']}")
        print(f"source: {loaded['source']}")
        print(f"endpoint: {loaded['endpoint']}")

    except RawCaptureRepositoryError as exc:
        raise SystemExit(f"Erro no repositório de raw capture: {exc}") from exc


if __name__ == "__main__":
    main()
