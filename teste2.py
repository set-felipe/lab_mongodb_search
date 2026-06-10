from __future__ import annotations

from pprint import pprint

from app.agentic_search.query_understanding import understand_query


EXAMPLES = [
    "editais de Sao Paulo",
    "editais de instrumentos musicais no Paran\u00e1",
    "preg\u00f5es eletr\u00f4nicos para merenda escolar em S\u00e3o Paulo em 2026",
    "Edital 021/2026",
    "Munic\u00edpio de Imba\u00fa",
    "editais de educa\u00e7\u00e3o",
]


for example in EXAMPLES:
    result = understand_query(example)
    pprint(
        {
            "original_query": result.original_query,
            "normalized_query": result.normalized_query,
            "filters": result.filters,
            "remaining_text": result.remaining_text,
            "search_terms": result.search_terms,
        }
    )
    print("-" * 80)
