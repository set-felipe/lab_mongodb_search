from __future__ import annotations

import html
import re

from app.domain.models import EditalResumo


_WHITESPACE_RE = re.compile(r"\s+")


def normalize_free_text(value: str | None) -> str:
    if not value:
        return ""

    text = html.unescape(value)
    text = text.replace("\u00a0", " ")
    text = _WHITESPACE_RE.sub(" ", text).strip()
    return text


def build_single_chunk_text(edital: EditalResumo) -> str:
    return normalize_free_text(edital.description)


def build_retrieval_text(edital: EditalResumo) -> str:
    return build_single_chunk_text(edital)
