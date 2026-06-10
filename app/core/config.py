from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")


def _get_env(name: str, default: str | None = None, *, required: bool = False) -> str:
    value = os.environ.get(name, default)

    if required and (value is None or value == ""):
        raise ValueError(f"Variável de ambiente obrigatória ausente: {name}")

    if value is None:
        raise ValueError(f"Configuração inválida para {name}")

    return value


def _get_env_int(name: str, default: int) -> int:
    raw_value = os.environ.get(name)

    if raw_value is None or raw_value == "":
        value = default
    else:
        try:
            value = int(raw_value)
        except ValueError as exc:
            raise ValueError(f"{name} deve ser um inteiro. Valor recebido: {raw_value}") from exc

    if value <= 0:
        raise ValueError(f"{name} deve ser maior que zero. Valor recebido: {value}")

    return value


def _get_env_optional_int(name: str, default: int | None = None) -> int | None:
    raw_value = os.environ.get(name)

    if raw_value is None or raw_value == "":
        return default

    try:
        value = int(raw_value)
    except ValueError as exc:
        raise ValueError(f"{name} deve ser um inteiro. Valor recebido: {raw_value}") from exc

    if value <= 0:
        raise ValueError(f"{name} deve ser maior que zero. Valor recebido: {value}")

    return value


def _get_env_bool(name: str, default: bool = False) -> bool:
    raw_value = os.environ.get(name)

    if raw_value is None or raw_value == "":
        return default

    return raw_value.strip().lower() in {"1", "true", "t", "yes", "y", "on"}


@dataclass(frozen=True)
class Settings:
    app_name: str
    app_env: str
    debug: bool
    log_level: str

    pncp_base_url: str
    pncp_search_path: str

    http_timeout: int
    default_page_size: int

    mongodb_uri: str
    mongodb_db_name: str
    mongodb_server_selection_timeout_ms: int
    mongodb_raw_captures_collection: str
    mongodb_editais_collection: str
    mongodb_sync_runs_collection: str
    mongodb_edital_chunks_collection: str
    embedding_model_name: str
    embedding_output_dimension: int | None
    embedding_device: str
    embedding_batch_size: int
    embedding_normalize: bool
    embedding_document_prefix: str
    embedding_query_prefix: str
    embedding_token_count_mode: str
    voyage_api_key: str | None
    openai_api_key: str | None
    openai_planner_model: str
    openai_responder_model: str
    agentic_search_index: str
    agentic_vector_index: str
    agentic_result_limit: int

    raw_data_dir: Path
    @property
    def pncp_search_url(self) -> str:
        base = self.pncp_base_url.rstrip("/")
        path = self.pncp_search_path

        if not path.startswith("/"):
            path = f"/{path}"

        return f"{base}{path}"


def load_settings() -> Settings:
    default_raw_dir = (BASE_DIR / "data" / "raw").resolve()

    return Settings(
        embedding_model_name=_get_env("EMBEDDING_MODEL_NAME", "voyage-4"),
        embedding_output_dimension=_get_env_optional_int("EMBEDDING_OUTPUT_DIMENSION", 1024),
        embedding_device=_get_env("EMBEDDING_DEVICE", "cpu"),
        embedding_batch_size=_get_env_int("EMBEDDING_BATCH_SIZE", 16),
        embedding_normalize=_get_env_bool("EMBEDDING_NORMALIZE", True),
        embedding_document_prefix=_get_env("EMBEDDING_DOCUMENT_PREFIX", ""),
        embedding_query_prefix=_get_env("EMBEDDING_QUERY_PREFIX", ""),
        embedding_token_count_mode=_get_env("EMBEDDING_TOKEN_COUNT_MODE", "approximate"),
        voyage_api_key=os.environ.get("VOYAGE_API_KEY") or None,
        openai_api_key=os.environ.get("OPENAI_API_KEY") or None,
        openai_planner_model=_get_env("OPENAI_PLANNER_MODEL", "gpt-4o-mini"),
        openai_responder_model=_get_env("OPENAI_RESPONDER_MODEL", "gpt-4o-mini"),
        agentic_search_index=_get_env("AGENTIC_SEARCH_INDEX", "editais_search"),
        agentic_vector_index=_get_env("AGENTIC_VECTOR_INDEX", "editais_vector_idx"),
        agentic_result_limit=_get_env_int("AGENTIC_RESULT_LIMIT", 10),

        app_name=_get_env("APP_NAME", "pncp-data-service"),
        app_env=_get_env("APP_ENV", "dev"),
        debug=_get_env_bool("DEBUG", False),
        log_level=_get_env("LOG_LEVEL", "INFO"),

        pncp_base_url=_get_env("PNCP_BASE_URL", "https://pncp.gov.br"),
        pncp_search_path=_get_env("PNCP_SEARCH_PATH", "/api/search/"),

        http_timeout=_get_env_int("HTTP_TIMEOUT", 30),
        default_page_size=_get_env_int("DEFAULT_PAGE_SIZE", 10),

        mongodb_uri=_get_env("MONGODB_URI", required=True),
        mongodb_db_name=_get_env("MONGODB_DB_NAME", "pncp"),
        mongodb_server_selection_timeout_ms=_get_env_int(
            "MONGODB_SERVER_SELECTION_TIMEOUT_MS",
            5000,
        ),
        mongodb_raw_captures_collection=_get_env(
            "MONGODB_RAW_CAPTURES_COLLECTION",
            "raw_captures",
        ),
        mongodb_editais_collection=_get_env(
            "MONGODB_EDITAIS_COLLECTION",
            "editais_resumo",
        ),
        mongodb_sync_runs_collection=_get_env(
            "MONGODB_SYNC_RUNS_COLLECTION",
            "sync_runs",
        ),
        mongodb_edital_chunks_collection=_get_env(
            "MONGODB_EDITAL_CHUNKS_COLLECTION",
            "edital_chunks",
        ),

        raw_data_dir=Path(_get_env("RAW_DATA_DIR", str(default_raw_dir))).resolve(),
    )


settings = load_settings()
