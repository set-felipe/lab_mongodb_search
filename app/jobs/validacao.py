from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.collectors.pncp_search_client import (
    PNCPSearchClient,
    PNCPSearchClientError,
)
from app.storage.raw_capture_store import (
    RawCaptureStore,
    RawCaptureStoreError,
)


REQUIRED_ROOT_KEYS = {"items"}

# contrato mínimo: poucos campos e bem importantes
REQUIRED_ITEM_KEYS = {
    "numero_controle_pncp",
    "item_url",
    "orgao_cnpj",
}


def assert_root_payload(payload: dict[str, Any]) -> None:
    if not isinstance(payload, dict):
        raise AssertionError(
            f"Payload inválido: esperado dict, recebido {type(payload).__name__}"
        )

    missing_keys = REQUIRED_ROOT_KEYS - payload.keys()
    if missing_keys:
        raise AssertionError(
            f"Payload sem chaves obrigatórias no nível raiz: {sorted(missing_keys)}"
        )

    if not isinstance(payload["items"], list):
        raise AssertionError(
            f"'items' deveria ser list, mas veio {type(payload['items']).__name__}"
        )


def assert_items_contract(items: list[dict[str, Any]], expected_page_size: int) -> None:
    if len(items) > expected_page_size:
        raise AssertionError(
            f"Quantidade de itens maior que o page_size. "
            f"items={len(items)} page_size={expected_page_size}"
        )

    if not items:
        print("Aviso: a página retornou 0 itens. O endpoint respondeu, mas não há resultados nessa consulta.")
        return

    first = items[0]

    if not isinstance(first, dict):
        raise AssertionError(
            f"O primeiro item deveria ser dict, mas veio {type(first).__name__}"
        )

    missing_item_keys = REQUIRED_ITEM_KEYS - first.keys()
    if missing_item_keys:
        raise AssertionError(
            f"Primeiro item sem chaves obrigatórias: {sorted(missing_item_keys)}"
        )

    # checks leves para não tornar o teste frágil demais
    if not first["numero_controle_pncp"]:
        raise AssertionError("'numero_controle_pncp' veio vazio no primeiro item.")

    if not str(first["item_url"]).startswith("/"):
        raise AssertionError(
            f"'item_url' inesperado: {first['item_url']!r}. Era esperado caminho relativo."
        )

    if len(str(first["orgao_cnpj"])) != 14:
        raise AssertionError(
            f"'orgao_cnpj' inesperado: {first['orgao_cnpj']!r}. Era esperado CNPJ com 14 dígitos."
        )


def assert_raw_file(metadata, original_payload: dict[str, Any]) -> None:
    path = metadata.raw_file_path

    if not path.exists():
        raise AssertionError(f"Arquivo bruto não foi criado: {path}")

    if metadata.file_size_bytes <= 0:
        raise AssertionError(f"Arquivo bruto está vazio: {path}")

    reloaded = json.loads(path.read_text(encoding="utf-8"))

    if reloaded != original_payload:
        raise AssertionError(
            "O JSON salvo em disco difere do payload recebido pela API."
        )


def print_summary(payload: dict[str, Any], raw_path: Path) -> None:
    items = payload.get("items", [])
    print("\nValidação concluída com sucesso.")
    print(f"- Quantidade de itens recebidos: {len(items)}")
    print(f"- Arquivo bruto salvo em: {raw_path}")

    if items:
        first = items[0]
        print("- Exemplo do primeiro item:")
        print(f"  numero_controle_pncp: {first.get('numero_controle_pncp')}")
        print(f"  item_url: {first.get('item_url')}")
        print(f"  orgao_cnpj: {first.get('orgao_cnpj')}")
        print(f"  title: {first.get('title')}")


def main() -> None:
    page = 1
    page_size = 10

    try:
        with PNCPSearchClient() as client:
            payload = client.fetch_page(
                page=page,
                page_size=page_size,
                status="recebendo_proposta",
                tipos_documento="edital",
                ordenacao="-data",
            )

        assert_root_payload(payload)

        items = payload["items"]
        assert_items_contract(items, expected_page_size=page_size)

        store = RawCaptureStore()
        metadata = store.save_json(
            payload=payload,
            source="pncp_search",
            page=page,
            prefix="search_validation",
        )

        assert_raw_file(metadata, payload)
        print_summary(payload, metadata.raw_file_path)

    except (PNCPSearchClientError, RawCaptureStoreError, AssertionError) as exc:
        print("\nValidação falhou.")
        print(f"Motivo: {exc}")
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
