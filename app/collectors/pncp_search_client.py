from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit, urlunsplit

import requests
from requests import Response, Session
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

from app.core.config import settings


class PNCPSearchClientError(Exception):
    """Erro de comunicação ou contrato com o endpoint de busca do PNCP."""


class PNCPSearchClient:
    def __init__(
        self,
        *,
        base_url: str | None = None,
        timeout: int | None = None,
        default_page_size: int | None = None,
        session: Session | None = None,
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
        self.session = session if session is not None else self._build_session()

    def _resolve_api_url(self, value: str) -> str:
        parsed = urlsplit(value)

        if parsed.path.startswith("/app/editais") or parsed.path == "/app":
            return urlunsplit((parsed.scheme, parsed.netloc, "/api/search/", "", ""))

        if parsed.path.rstrip("/") == "/api/search":
            return urlunsplit((parsed.scheme, parsed.netloc, "/api/search/", "", ""))

        return value

    def _build_session(self) -> Session:
        session = requests.Session()

        session.headers.update(
            {
                "Accept": "application/json, text/plain, */*",
                "User-Agent": f"{settings.app_name}/0.1",
            }
        )

        retry = Retry(
            total=5,
            connect=3,
            read=3,
            status=3,
            backoff_factor=1.0,
            allowed_methods=frozenset({"GET"}),
            status_forcelist={429, 500, 502, 503, 504},
            respect_retry_after_header=True,
        )

        adapter = HTTPAdapter(
            max_retries=retry,
            pool_connections=10,
            pool_maxsize=10,
        )

        session.mount("https://", adapter)
        session.mount("http://", adapter)

        return session

    def fetch_page(
        self,
        *,
        page: int = 1,
        page_size: int | None = None,
        status: str = "recebendo_proposta",
        tipos_documento: str = "edital",
        ordenacao: str = "-data",
        extra_params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        params = self._build_params(
            page=page,
            page_size=page_size,
            status=status,
            tipos_documento=tipos_documento,
            ordenacao=ordenacao,
            extra_params=extra_params,
        )

        try:
            response = self.session.get(
                self.base_url,
                params=params,
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise PNCPSearchClientError(
                f"Falha de rede ao consultar o PNCP: {exc}"
            ) from exc

        return self._parse_response(response)

    def _build_params(
        self,
        *,
        page: int,
        page_size: int | None,
        status: str,
        tipos_documento: str,
        ordenacao: str,
        extra_params: dict[str, Any] | None,
    ) -> dict[str, Any]:
        resolved_page_size = page_size if page_size is not None else self.default_page_size

        if page <= 0:
            raise ValueError(f"'page' deve ser maior que zero. Recebido: {page}")

        if resolved_page_size <= 0:
            raise ValueError(
                f"'page_size' deve ser maior que zero. Recebido: {resolved_page_size}"
            )

        params: dict[str, Any] = {
            "tipos_documento": tipos_documento,
            "ordenacao": ordenacao,
            "pagina": page,
            "tam_pagina": resolved_page_size,
            "status": status,
        }

        if extra_params:
            params.update(extra_params)

        return {
            key: value
            for key, value in params.items()
            if value is not None and value != ""
        }

    def _parse_response(self, response: Response) -> dict[str, Any]:
        try:
            response.raise_for_status()
        except requests.HTTPError as exc:
            body_preview = response.text[:500]
            raise PNCPSearchClientError(
                f"PNCP retornou HTTP {response.status_code}. "
                f"URL: {response.url}. "
                f"Trecho do corpo: {body_preview}"
            ) from exc

        try:
            payload = response.json()
        except ValueError as exc:
            raise PNCPSearchClientError(
                f"Resposta do PNCP não é um JSON válido. URL: {response.url}"
            ) from exc

        if not isinstance(payload, dict):
            raise PNCPSearchClientError(
                f"JSON inesperado: esperado dict, recebido {type(payload).__name__}"
            )

        return payload

    def close(self) -> None:
        self.session.close()

    def __enter__(self) -> "PNCPSearchClient":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()
