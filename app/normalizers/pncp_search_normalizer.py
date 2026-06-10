from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from app.domain.models import EditalResumo


class PNCPSearchNormalizationError(Exception):
    """Erro ao normalizar payload do endpoint de busca do PNCP."""


def normalize_search_payload(
    payload: dict[str, Any],
    *,
    captured_at: datetime,
    raw_hash: str,
    raw_file_path: str,
    source: str = "pncp_search",
) -> list[EditalResumo]:
    if not isinstance(payload, dict):
        raise PNCPSearchNormalizationError(
            f"Payload inválido: esperado dict, recebido {type(payload).__name__}"
        )

    items = payload.get("items")

    if items is None:
        raise PNCPSearchNormalizationError(
            "Payload inválido: chave 'items' não encontrada."
        )

    if not isinstance(items, list):
        raise PNCPSearchNormalizationError(
            f"Payload inválido: 'items' deveria ser list, mas veio {type(items).__name__}"
        )

    resultados: list[EditalResumo] = []

    for index, item in enumerate(items):
        try:
            resultado = normalize_search_item(
                item,
                captured_at=captured_at,
                raw_hash=raw_hash,
                raw_file_path=raw_file_path,
                source=source,
            )
            resultados.append(resultado)
        except Exception as exc:
            raise PNCPSearchNormalizationError(
                f"Erro ao normalizar item de índice {index}: {exc}"
            ) from exc

    return resultados


def normalize_search_item(
    item: dict[str, Any],
    *,
    captured_at: datetime,
    raw_hash: str,
    raw_file_path: str,
    source: str = "pncp_search",
) -> EditalResumo:
    if not isinstance(item, dict):
        raise PNCPSearchNormalizationError(
            f"Item inválido: esperado dict, recebido {type(item).__name__}"
        )

    numero_controle_pncp = _as_non_empty_str(item.get("numero_controle_pncp"))

    if numero_controle_pncp is None:
        raise PNCPSearchNormalizationError(
            "Campo obrigatório ausente ou vazio: 'numero_controle_pncp'"
        )

    source_record_id = numero_controle_pncp

    return EditalResumo(
        source=source,
        source_record_id=source_record_id,
        numero_controle_pncp=numero_controle_pncp,

        title=_as_optional_str(item.get("title")),
        description=_as_optional_str(item.get("description")),
        item_url=_as_optional_str(item.get("item_url")),

        orgao_cnpj=_as_optional_str(item.get("orgao_cnpj")),
        orgao_nome=_as_optional_str(item.get("orgao_nome")),
        municipio_nome=_as_optional_str(item.get("municipio_nome")),
        uf=_as_optional_str(item.get("uf")),

        ano=_as_optional_int(item.get("ano")),
        numero_sequencial=_as_optional_int(item.get("numero_sequencial")),

        modalidade_licitacao_nome=_as_optional_str(item.get("modalidade_licitacao_nome")),
        situacao_nome=_as_optional_str(item.get("situacao_nome")),

        data_publicacao_pncp=_as_optional_datetime(item.get("data_publicacao_pncp")),
        data_atualizacao_pncp=_as_optional_datetime(item.get("data_atualizacao_pncp")),

        valor_global=_as_optional_decimal(item.get("valor_global")),

        captured_at=_ensure_aware_datetime(captured_at),
        raw_hash=_as_non_empty_str(raw_hash) or "",
        raw_file_path=_as_non_empty_str(raw_file_path) or "",
    )


def _as_optional_str(value: Any) -> str | None:
    if value is None:
        return None

    text = str(value).strip()
    return text or None


def _as_non_empty_str(value: Any) -> str | None:
    text = _as_optional_str(value)
    return text if text else None


def _as_optional_int(value: Any) -> int | None:
    if value is None or value == "":
        return None

    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise PNCPSearchNormalizationError(
            f"Valor inválido para inteiro: {value!r}"
        ) from exc


def _as_optional_decimal(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None

    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise PNCPSearchNormalizationError(
            f"Valor inválido para decimal: {value!r}"
        ) from exc


def _as_optional_datetime(value: Any) -> datetime | None:
    if value is None or value == "":
        return None

    if isinstance(value, datetime):
        return _ensure_aware_datetime(value)

    text = str(value).strip()
    if not text:
        return None

    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise PNCPSearchNormalizationError(
            f"Valor inválido para datetime ISO-8601: {value!r}"
        ) from exc

    return _ensure_aware_datetime(parsed)


def _ensure_aware_datetime(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value