from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

from app.core.config import settings


class RawCaptureStoreError(Exception):
    """Erro ao serializar ou salvar uma captura bruta."""


@dataclass(frozen=True)
class RawCaptureMetadata:
    source: str
    page: int | None
    captured_at: datetime
    raw_hash: str
    raw_file_path: Path
    file_size_bytes: int


class RawCaptureStore:
    def __init__(self, base_dir: Path | None = None) -> None:
        self.base_dir = Path(base_dir) if base_dir is not None else settings.raw_data_dir

    def save_json(
        self,
        *,
        payload: Any,
        source: str,
        page: int | None = None,
        prefix: str = "capture",
    ) -> RawCaptureMetadata:
        source_name = self._normalize_source_name(source)

        if page is not None and page <= 0:
            raise ValueError(f"'page' deve ser maior que zero quando informado. Recebido: {page}")

        captured_at = datetime.now(UTC)
        serialized = self._serialize_payload(payload)
        raw_hash = self._build_hash(serialized)

        output_path = self._build_output_path(
            source_name=source_name,
            captured_at=captured_at,
            raw_hash=raw_hash,
            page=page,
            prefix=prefix,
        )

        self._write_text(output_path, serialized)

        return RawCaptureMetadata(
            source=source_name,
            page=page,
            captured_at=captured_at,
            raw_hash=raw_hash,
            raw_file_path=output_path,
            file_size_bytes=output_path.stat().st_size,
        )

    def _serialize_payload(self, payload: Any) -> str:
        try:
            return json.dumps(
                payload,
                ensure_ascii=False,
                sort_keys=True,
                indent=2,
            )
        except (TypeError, ValueError) as exc:
            raise RawCaptureStoreError(
                f"Falha ao serializar payload para JSON: {exc}"
            ) from exc

    def _build_hash(self, serialized_payload: str) -> str:
        return sha256(serialized_payload.encode("utf-8")).hexdigest()

    def _build_output_path(
        self,
        *,
        source_name: str,
        captured_at: datetime,
        raw_hash: str,
        page: int | None,
        prefix: str,
    ) -> Path:
        date_partition = Path(
            source_name,
            f"{captured_at:%Y}",
            f"{captured_at:%m}",
            f"{captured_at:%d}",
        )

        timestamp = captured_at.strftime("%Y%m%dT%H%M%S%fZ")
        page_part = f"_page_{page:05d}" if page is not None else ""
        short_hash = raw_hash[:16]

        filename = f"{prefix}_{timestamp}{page_part}_{short_hash}.json"
        return self.base_dir / date_partition / filename

    def _write_text(self, path: Path, content: str) -> None:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        except OSError as exc:
            raise RawCaptureStoreError(
                f"Falha ao gravar captura bruta em disco: {path}"
            ) from exc

    def _normalize_source_name(self, source: str) -> str:
        cleaned = source.strip().lower()

        if not cleaned:
            raise ValueError("'source' não pode ser vazio.")

        cleaned = re.sub(r"[^a-z0-9_-]+", "_", cleaned)
        cleaned = cleaned.strip("_")

        if not cleaned:
            raise ValueError("'source' ficou inválido após normalização.")

        return cleaned