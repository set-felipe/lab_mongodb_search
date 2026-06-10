from __future__ import annotations

import asyncio
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import httpx

from app.core.config import settings


class AsyncPNCPSearchClientError(Exception):
    """Erro de comunicacao com o endpoint assincrono do PNCP."""


class AsyncPNCPSearchClient:
    def __init__(
        self,
        *,
        base_url: str | None = None,
        timeout: int | None = None,
        default_page_size: int | None = None,
    ) -> None:
        self.base_url = self._resolve_api_url(
            base_url if base_url is not None else settings.pncp_search_url
        )
        self.timeout = timeout if timeout is not None else settings.http_timeout
        self.default_page_size = (
            default_page_size
            if default_page_size is not None
            else settings.default_page_size
        )
        self._client: httpx.AsyncClient | None = None

    def _resolve_api_url(self, value: str) -> str:
        parsed = urlsplit(value)

        if parsed.path.startswith("/app/editais") or parsed.path == "/app":
            return urlunsplit((parsed.scheme, parsed.netloc, "/api/search/", "", ""))

        if parsed.path.rstrip("/") == "/api/search":
            return urlunsplit((parsed.scheme, parsed.netloc, "/api/search/", "", ""))

        return value

    async def __aenter__(self) -> "AsyncPNCPSearchClient":
        self._client = httpx.AsyncClient(
            headers={
                "Accept": "application/json, text/plain, */*",
                "User-Agent": f"{settings.app_name}/0.1",
            },
            timeout=self.timeout,
        )
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.close()

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def fetch_page(
        self,
        *,
        page: int,
        page_size: int | None = None,
        status: str = "recebendo_proposta",
        tipos_documento: str = "edital",
        ordenacao: str = "-data",
    ) -> dict[str, Any]:
        if self._client is None:
            raise RuntimeError(
                "AsyncPNCPSearchClient deve ser usado com 'async with'."
            )

        resolved_page_size = page_size if page_size is not None else self.default_page_size

        if page <= 0:
            raise ValueError(f"'page' deve ser maior que zero. Recebido: {page}")

        if resolved_page_size <= 0:
            raise ValueError(
                f"'page_size' deve ser maior que zero. Recebido: {resolved_page_size}"
            )

        params = {
            "tipos_documento": tipos_documento,
            "ordenacao": ordenacao,
            "pagina": page,
            "tam_pagina": resolved_page_size,
            "status": status,
        }

        response = await self._get_with_retries(page=page, params=params)

        try:
            payload = response.json()
        except ValueError as exc:
            body_preview = response.text[:300]
            raise AsyncPNCPSearchClientError(
                f"Resposta invalida do PNCP na pagina {page}: JSON malformado. "
                f"URL: {response.url}. Trecho: {body_preview}"
            ) from exc

        if not isinstance(payload, dict):
            raise AsyncPNCPSearchClientError(
                f"Payload inesperado na pagina {page}: esperado dict, "
                f"recebido {type(payload).__name__}"
            )

        return payload

    async def _get_with_retries(
        self,
        *,
        page: int,
        params: dict[str, Any],
    ) -> httpx.Response:
        if self._client is None:
            raise RuntimeError(
                "AsyncPNCPSearchClient deve ser usado com 'async with'."
            )

        last_error: httpx.HTTPError | None = None
        last_url = self.base_url

        for attempt in range(1, 4):
            try:
                response = await self._client.get(self.base_url, params=params)
                last_url = str(response.request.url)
                response.raise_for_status()
                return response
            except httpx.HTTPError as exc:
                last_error = exc
                if attempt == 3:
                    break
                await asyncio.sleep(0.8 * attempt)

        raise AsyncPNCPSearchClientError(
            f"Falha ao consultar o PNCP na pagina {page}. "
            f"URL chamada: {last_url}. Erro: {last_error!r}"
        ) from last_error
