from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any


UF_MAP = {
    "acre": "AC",
    "ac": "AC",
    "alagoas": "AL",
    "al": "AL",
    "amapa": "AP",
    "ap": "AP",
    "amazonas": "AM",
    "am": "AM",
    "bahia": "BA",
    "ba": "BA",
    "ceara": "CE",
    "ce": "CE",
    "distrito federal": "DF",
    "brasilia": "DF",
    "df": "DF",
    "espirito santo": "ES",
    "es": "ES",
    "goias": "GO",
    "go": "GO",
    "maranhao": "MA",
    "ma": "MA",
    "mato grosso do sul": "MS",
    "ms": "MS",
    "mato grosso": "MT",
    "mt": "MT",
    "minas gerais": "MG",
    "mg": "MG",
    "estado do para": "PA",
    "pa": "PA",
    "paraiba": "PB",
    "pb": "PB",
    "parana": "PR",
    "pr": "PR",
    "pernambuco": "PE",
    "pe": "PE",
    "piaui": "PI",
    "pi": "PI",
    "rio de janeiro": "RJ",
    "rj": "RJ",
    "rio grande do norte": "RN",
    "rn": "RN",
    "rio grande do sul": "RS",
    "rs": "RS",
    "rondonia": "RO",
    "ro": "RO",
    "roraima": "RR",
    "rr": "RR",
    "santa catarina": "SC",
    "sc": "SC",
    "sao paulo": "SP",
    "sp": "SP",
    "sergipe": "SE",
    "tocantins": "TO",
    "to": "TO",
}

MODALIDADE_MAP = {
    "pregao eletronico": "Preg\u00e3o - Eletr\u00f4nico",
    "pregoes eletronicos": "Preg\u00e3o - Eletr\u00f4nico",
    "pregao presencial": "Preg\u00e3o - Presencial",
    "pregoes presenciais": "Preg\u00e3o - Presencial",
    "concorrencia": "Concorr\u00eancia",
    "dispensa": "Dispensa",
}

GENERIC_DOMAIN_TERMS = {
    "edital",
    "editais",
    "licitacao",
    "licitacoes",
    "pncp",
}

CONNECTOR_TERMS = {
    "de",
    "do",
    "da",
    "dos",
    "das",
    "em",
    "no",
    "na",
    "nos",
    "nas",
    "para",
    "com",
    "sobre",
    "por",
    "e",
}


@dataclass(frozen=True)
class QueryUnderstandingResult:
    original_query: str
    normalized_query: str
    filters: dict[str, Any]
    remaining_text: str
    search_terms: list[str]


def normalize_text(value: str) -> str:
    value = value.casefold()
    value = unicodedata.normalize("NFD", value)
    value = "".join(
        char for char in value
        if unicodedata.category(char) != "Mn"
    )
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def normalize_filters(filters: dict[str, Any]) -> dict[str, Any]:
    normalized: dict[str, Any] = {}

    for key, value in filters.items():
        if value is None or value == "":
            continue

        if key == "uf":
            normalized[key] = UF_MAP.get(
                normalize_text(str(value)),
                str(value).upper(),
            )
        elif key == "modalidade_licitacao_nome":
            normalized[key] = MODALIDADE_MAP.get(
                normalize_text(str(value)),
                value,
            )
        elif key == "year":
            year = int(value)
            normalized["data_publicacao_pncp"] = {
                "$gte": datetime(year, 1, 1, tzinfo=UTC),
                "$lt": datetime(year + 1, 1, 1, tzinfo=UTC),
            }
        else:
            normalized[key] = value

    return normalized


def _normalize_with_mapping(value: str) -> tuple[str, list[int]]:
    normalized_chars: list[str] = []
    index_map: list[int] = []

    for index, char in enumerate(value):
        folded = unicodedata.normalize("NFD", char.casefold())
        for folded_char in folded:
            if unicodedata.category(folded_char) == "Mn":
                continue
            normalized_chars.append(folded_char)
            index_map.append(index)

    return "".join(normalized_chars), index_map


def _find_alias(
    question: str,
    aliases: dict[str, str],
) -> tuple[str, str, tuple[int, int]] | None:
    normalized_question, index_map = _normalize_with_mapping(question)

    for label, value in sorted(aliases.items(), key=lambda item: len(item[0]), reverse=True):
        normalized_label = normalize_text(label)
        match = re.search(rf"\b{re.escape(normalized_label)}\b", normalized_question)
        if not match:
            continue

        start = index_map[match.start()]
        end = index_map[match.end() - 1] + 1
        return label, value, (start, end)

    return None


def _find_regex(
    question: str,
    pattern: str,
    *,
    flags: int = re.I,
) -> tuple[re.Match[str], tuple[int, int]] | None:
    match = re.search(pattern, question, flags)
    if not match:
        return None
    return match, match.span()


def extract_filters_and_terms(question: str) -> tuple[dict[str, Any], list[str], list[tuple[int, int]]]:
    filters: dict[str, Any] = {}
    search_terms: list[str] = []
    spans: list[tuple[int, int]] = []

    uf_match = _find_alias(question, UF_MAP)
    if uf_match:
        _, uf, span = uf_match
        filters["uf"] = uf
        spans.append(span)

    modalidade_match = _find_alias(question, MODALIDADE_MAP)
    if modalidade_match:
        _, modalidade, span = modalidade_match
        filters["modalidade_licitacao_nome"] = modalidade
        spans.append(span)

    edital_match = _find_regex(
        question,
        r"\b(?:edital\s*)?(?:n[ºo]\.?\s*)?\d+/\d{4}\b",
    )
    if edital_match:
        match, span = edital_match
        search_terms.append(match.group(0).strip())
        spans.append(span)

    year_match = _find_regex(question, r"\b(20\d{2})\b")
    if year_match:
        match, span = year_match
        overlaps_exact_term = any(
            span[0] < exact_span[1] and exact_span[0] < span[1]
            for exact_span in spans
        )
        if not overlaps_exact_term:
            filters["year"] = int(match.group(1))
            spans.append(span)

    municipio_match = _find_regex(
        question,
        r"\bmunic[ií]pio\s+de\s+([\wÀ-ÿ .'\-]+?)(?=\s+(?:em|no|na|para|sobre|com|de)\b|[,.;!?]|$)",
    )
    if municipio_match:
        match, span = municipio_match
        filters["municipio_nome"] = match.group(1).strip(" .,'\"")
        spans.append(span)

    orgao_match = _find_regex(
        question,
        r"\b[oó]rg[aã]o\s+([\wÀ-ÿ .'\-]+?)(?=\s+(?:em|no|na|para|sobre|com|de)\b|[,.;!?]|$)",
    )
    if orgao_match:
        match, span = orgao_match
        filters["orgao_nome"] = match.group(1).strip(" .,'\"")
        spans.append(span)

    return filters, search_terms, spans


def extract_filters(question: str) -> dict[str, Any]:
    filters, _, _ = extract_filters_and_terms(question)
    return filters


def extract_semantic_query(
    question: str,
    filters: dict[str, Any] | None = None,
    spans: list[tuple[int, int]] | None = None,
) -> str:
    del filters
    remaining = question

    for start, end in sorted(spans or [], reverse=True):
        remaining = f"{remaining[:start]} {remaining[end:]}"

    remaining = re.sub(r"\s+", " ", remaining)
    return _cleanup_semantic_query(remaining)


def _cleanup_semantic_query(value: str) -> str:
    value = value.strip(" .,'\"")
    connectors = _connector_pattern()

    value = re.sub(
        rf"\b({connectors})\s+\1\b",
        r"\1",
        value,
        flags=re.I,
    )
    value = re.sub(rf"^(?:{connectors})\b\s+", "", value, flags=re.I)
    value = re.sub(rf"\s+\b(?:{connectors})$", "", value, flags=re.I)
    value = re.sub(r"\s+", " ", value)
    return value.strip(" .,'\"")


def _connector_pattern() -> str:
    return "(?:" + "|".join(sorted(CONNECTOR_TERMS, key=len, reverse=True)) + ")"


def has_semantic_content(value: str) -> bool:
    normalized = normalize_text(value)
    words = re.findall(r"\b\w+\b", normalized)

    meaningful_words = [
        word
        for word in words
        if word not in CONNECTOR_TERMS
        and word not in GENERIC_DOMAIN_TERMS
    ]

    return bool(meaningful_words)


def understand_query(question: str) -> QueryUnderstandingResult:
    raw_filters, search_terms, spans = extract_filters_and_terms(question)
    filters = normalize_filters(raw_filters)
    remaining_text = extract_semantic_query(question, raw_filters, spans)
    if not has_semantic_content(remaining_text):
        remaining_text = ""

    return QueryUnderstandingResult(
        original_query=question,
        normalized_query=normalize_text(question),
        filters=filters,
        remaining_text=remaining_text,
        search_terms=search_terms,
    )
