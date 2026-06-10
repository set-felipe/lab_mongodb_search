from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any


UF_MAP = {
    "paraná": "PR",
    "pr": "PR",
    "são paulo": "SP",
    "sp": "SP",
    "rio de janeiro": "RJ",
    "rj": "RJ",
    "minas gerais": "MG",
    "mg": "MG",
    "rio grande do sul": "RS",
    "rs": "RS",
}

MODALIDADE_MAP = {
    "pregão eletrônico": "Pregão - Eletrônico",
    "pregões eletrônicos": "Pregão - Eletrônico",
    "pregão presencial": "Pregão - Presencial",
    "pregões presenciais": "Pregão - Presencial",
    "concorrência": "Concorrência",
    "dispensa": "Dispensa",
}


def normalize_filters(filters: dict[str, Any]) -> dict[str, Any]:
    normalized: dict[str, Any] = {}

    for key, value in filters.items():
        if value is None or value == "":
            continue

        if key == "uf":
            normalized[key] = UF_MAP.get(str(value).casefold(), str(value).upper())
        elif key == "modalidade_licitacao_nome":
            normalized[key] = MODALIDADE_MAP.get(str(value).casefold(), value)
        elif key == "year":
            year = int(value)
            normalized["data_publicacao_pncp"] = {
                "$gte": datetime(year, 1, 1, tzinfo=UTC),
                "$lt": datetime(year + 1, 1, 1, tzinfo=UTC),
            }
        else:
            normalized[key] = value

    return normalized


def extract_filters(question: str) -> dict[str, Any]:
    searchable_question = question.casefold()
    filters: dict[str, Any] = {}

    for label, uf in UF_MAP.items():
        if re.search(rf"\b{re.escape(label.casefold())}\b", searchable_question):
            filters["uf"] = uf
            break

    for label, modalidade in MODALIDADE_MAP.items():
        if re.search(rf"\b{re.escape(label.casefold())}\b", searchable_question):
            filters["modalidade_licitacao_nome"] = modalidade
            break

    year_match = re.search(r"\b(20\d{2})\b", question)
    if year_match:
        filters["year"] = int(year_match.group(1))

    municipio_match = re.search(r"munic[ií]pio de ([\wÀ-ÿ \-]+)", question, re.I)
    if municipio_match:
        municipio = municipio_match.group(1).strip(" .,'\"")
        filters["municipio_nome"] = municipio

    return filters
