# Arquitetura do projeto — webscraping PNCP

Documento de referência que descreve **o que cada parte do código faz** e **como as partes se conectam**.

---

## Visão geral

O projeto ingere editais públicos do **PNCP** (Portal Nacional de Contratações Públicas), normaliza os dados, persiste no **MongoDB**, gera **chunks** de texto para busca semântica e calcula **embeddings** (Voyage AI) para RAG.

```mermaid
flowchart TB
    subgraph externo [Fontes externas]
        PNCP["API PNCP\n/api/search/"]
    end

    subgraph coleta [Coleta]
        SYNC["PNCPSearchClient\n(sync)"]
        ASYNC["AsyncPNCPSearchClient\n(async)"]
    end

    subgraph bruto [Camada bruta]
        FS["RawCaptureStore\narquivos JSON"]
        RAW["RawCaptureRepository\nMongoDB raw_captures"]
    end

    subgraph transform [Transformação]
        NORM["pncp_search_normalizer"]
        TEXT["edital_text_normalizer"]
    end

    subgraph persist [Persistência]
        ED["EditalRepository\neditais_resumo"]
        CH["EditalChunkRepository\nedital_chunks"]
    end

    subgraph rag [Pipeline RAG]
        CHK1["build_single_chunk"]
        CHK2["build_edital_chunks"]
        EMB["VoyageEmbedder"]
    end

    subgraph entrada [Pontos de entrada]
        API["FastAPI\napp/main.py"]
        JOBS["Jobs CLI\napp/jobs/*"]
        UI["RAG UI\nweb/rag-ui"]
    end

    PNCP --> SYNC & ASYNC
    SYNC --> FS & RAW & NORM
    ASYNC --> NORM
    NORM --> ED
    ED --> CHK1 & CHK2
    TEXT --> CHK1 & CHK2
    CHK1 & CHK2 --> CH
    CH --> EMB --> CH

    API --> JOBS
    UI --> API
    JOBS --> coleta & transform & persist & rag
```

---

## Ordem operacional recomendada

Para popular o pipeline de ponta a ponta:

```
1. Backfill de editais ativos   →  editais_resumo
2. Build de chunks              →  edital_chunks
3. Embed de chunks              →  edital_chunks (campo embedding)
4. (futuro) busca vetorial + chat RAG
```

Comandos típicos:

```bash
python -m app.jobs.backfill_active_editais_job
python -m app.jobs.build_edital_chunks_from_mongo_job
python -m app.jobs.embed_edital_chunks_job
```

Ou via API: `POST /editais/backfill-active`

---

## Estrutura de pastas

```
webscraping/
├── app/
│   ├── main.py                 # FastAPI app
│   ├── api/routes/             # Endpoints HTTP
│   ├── jobs/                   # Scripts CLI (entry points)
│   ├── services/               # Orquestração de negócio
│   ├── collectors/             # Clientes HTTP PNCP
│   ├── normalizers/            # API bruta → objetos de domínio
│   ├── chunkers/               # Edital → chunks de texto
│   ├── embeddings/             # Geração de vetores
│   ├── repositories/           # Acesso ao MongoDB
│   ├── domain/                 # Modelos de domínio (dataclasses)
│   ├── core/                   # Configuração (.env)
│   ├── db/                     # Conexão MongoDB
│   └── storage/                # Armazenamento bruto em disco
├── data/raw/                   # JSONs capturados (filesystem)
├── web/rag-ui/                 # UI estática (nginx)
├── docs/                       # Documentação
├── compose.yaml                # Docker Compose
├── Dockerfile
├── discovery.py                # Script Playwright (descoberta de API)
├── get.py                      # Parser HTML legado
└── teste.py                    # Smoke test manual
```

---

## Camadas e responsabilidades

### 1. Configuração — `app/core/config.py`

| O que faz | Carrega variáveis do `.env` e expõe o singleton `settings`. |
|-----------|-------------------------------------------------------------|
| Configura | PNCP (URL, timeout, page size), MongoDB (URI + nomes das collections), embeddings (modelo Voyage, dimensão, batch size), diretório de dados brutos. |
| Usado por | Quase todos os módulos (`collectors`, `repositories`, `embeddings`, `storage`). |

---

### 2. Domínio — `app/domain/models.py`

| Classe | Representa |
|--------|------------|
| `EditalResumo` | Edital normalizado: metadados (órgão, UF, valor, datas), rastreabilidade (`source`, `raw_hash`, `captured_at`). |
| `EditalChunk` | Pedaço de texto de um edital (multi-chunk): `chunk_id`, `edital_id`, `chunk_index`, métricas de tamanho. |
| `EditalSingleChunk` | Um chunk por edital (estratégia simplificada): `chunk_id = source_record_id`. |

**Quem usa:** normalizers → repositories → chunkers → embeddings.

---

### 3. Banco de dados — `app/db/`

| Arquivo | Função | Status |
|---------|--------|--------|
| `mongo.py` | `get_mongo_client()`, `get_database()` | **Ativo** — usado por todos os repositories |
| `session.py` | `get_session()` | Placeholder (não usado) |
| `tables.py` | `Edital`, `SyncRun` | Legado, substituído por `domain/models.py` |

---

### 4. Coletores — `app/collectors/`

Responsáveis por **buscar dados na API PNCP**.

| Classe | Arquivo | Protocolo | Método principal |
|--------|---------|-----------|------------------|
| `PNCPSearchClient` | `pncp_search_client.py` | Sync (`requests`) | `fetch_page(page, page_size, status, ...)` |
| `AsyncPNCPSearchClient` | `pncp_search_async_client.py` | Async (`httpx`) | `fetch_page(...)` com retry (3 tentativas) |

Ambos montam parâmetros (`tipos_documento=edital`, `ordenacao`, `pagina`, `tam_pagina`, `status`) e leem a URL de `settings.pncp_search_url`.

| Quem chama | Para quê |
|------------|----------|
| `BackfillActiveEditaisService` | Backfill paginado em paralelo (async) |
| `validate_raw_capture_repository_job` | Smoke test → MongoDB |
| `validacao.py`, `teste.py` | Validação manual / filesystem |

---

### 5. Normalizers — `app/normalizers/`

Transformam **payload bruto** em **objetos de domínio** ou **texto para retrieval**.

| Módulo | Funções | Saída |
|--------|---------|-------|
| `pncp_search_normalizer.py` | `normalize_search_payload()`, `normalize_search_item()` | `list[EditalResumo]` |
| `edital_text_normalizer.py` | `normalize_free_text()`, `build_single_chunk_text()` | String estruturada para chunk |

| Quem chama | Para quê |
|------------|----------|
| `BackfillActiveEditaisService` | Normalizar cada página da API |
| `SyncEditaisService` | Normalizar resultados de sync *(ver lacunas)* |
| `edital_single_chunk_builder`, `edital_chunker` | Montar texto dos chunks |
| `teste.py` | Teste manual |

---

### 6. Storage — `app/storage/`

| Classe | Arquivo | Função |
|--------|---------|--------|
| `RawCaptureStore` | `raw_capture_store.py` | Salva JSON bruto em `data/raw/{source}/{YYYY}/{MM}/{DD}/` |

Métodos: `save_json()`, `_build_output_path()`, `_build_hash()`.

| Quem chama | Para quê |
|------------|----------|
| `validacao.py` | Validação com arquivo em disco |
| `teste.py` | Smoke test end-to-end |

---

### 7. Repositories — `app/repositories/`

Camada de **persistência MongoDB**. Todos usam context manager (`with Repo() as repo:`) e leem nomes de collection de `settings`.

| Classe | Collection | Operações principais |
|--------|------------|----------------------|
| `EditalRepository` | `editais_resumo` | `ensure_indexes()`, `upsert_many()`, `iter_all()` |
| `EditalChunkRepository` | `edital_chunks` | `upsert_single_chunks()`, `iter_pending_embeddings()`, `set_embeddings()`, `ensure_indexes()` |
| `RawCaptureRepository` | `raw_captures` | `save_capture()`, `get_by_id()`, `count_by_source()` |
| `SyncRunRepository` | `sync_runs` | Stub (`start()`, `finish()`) — **não usado** |

| Quem chama | Para quê |
|------------|----------|
| `BackfillActiveEditaisService` | Upsert de editais |
| `BuildEditalChunksFromMongoService` | Ler editais, gravar chunks |
| `EmbedEditalChunksService` | Ler chunks pendentes, gravar embeddings |
| Jobs de validação | Smoke tests |

---

### 8. Chunkers — `app/chunkers/`

Convertem `EditalResumo` em texto indexável.

| Função | Arquivo | Estratégia |
|--------|---------|------------|
| `build_single_chunk()` | `edital_single_chunk_builder.py` | 1 chunk por edital |
| `build_edital_chunks()` | `edital_chunker.py` | Janela deslizante (180 palavras, overlap 30) |

Ambos usam `count_voyage_tokens()` para contagem de tokens e `edital_text_normalizer` para montar o texto.

| Quem chama | Para quê |
|------------|----------|
| `build_edital_chunks_from_mongo_service.py` | Pipeline single-chunk (produção) |
| `build_edital_chunks_service.py` | Pipeline multi-chunk *(ver lacunas)* |

---

### 9. Embeddings — `app/embeddings/`

| Classe / função | Arquivo | Backend |
|-----------------|---------|---------|
| `TextEmbedder` (Protocol) | `base.py` | Interface: `embed_documents`, `embed_query`, `count_tokens` |
| `VoyageEmbedder` | `voyage_embedder.py` | Voyage AI API — **usado em produção** |
| `SentenceTransformersEmbedder` | `sentence_transformers_embedder.py` | Local — disponível, não conectado |
| `count_voyage_tokens()` | `voyage_embedder.py` | Contagem de tokens nos chunkers |

| Quem chama | Para quê |
|------------|----------|
| `EmbedEditalChunksService` | Embeddar batches de chunks pendentes |
| Chunkers | Contagem de tokens |

---

### 10. Services — `app/services/`

Camada de **orquestração**: coordena collectors, normalizers, chunkers, embedders e repositories.

| Service | Arquivo | O que faz |
|---------|---------|-----------|
| `BackfillActiveEditaisService` | `backfill_active_editais_service.py` | Pagina editais ativos (`recebendo_proposta`) via async client, normaliza e faz upsert em lotes paralelos (`window_size`). Para quando encontra página vazia ou incompleta. |
| `BuildEditalChunksFromMongoService` | `build_edital_chunks_from_mongo_service.py` | Lê todos os editais, gera 1 chunk por edital, upsert em `edital_chunks`. |
| `BuildEditalChunksFromMongoService` | `build_edital_chunks_service.py` | **Mesmo nome**, estratégia multi-chunk com `replace_chunks_for_edital()`. |
| `EmbedEditalChunksService` | `embed_edital_chunks_service.py` | Itera chunks sem embedding, embedda em batch via Voyage, grava vetores. |
| `SyncEditaisService` | `sync_editais_service.py` | Sync simples: fetch → normalize → upsert. *(ver lacunas)* |

| Quem chama | Para quê |
|------------|----------|
| `app/api/routes/editais.py` | Endpoints HTTP |
| `app/jobs/*` | Execução via CLI |

---

### 11. Jobs — `app/jobs/`

**Entry points CLI** — wrappers finos que instanciam services e rodam `main()`.

| Job | Service / dependência | Função |
|-----|----------------------|--------|
| `backfill_active_editais_job.py` | `BackfillActiveEditaisService` | Backfill paginado de editais ativos |
| `build_edital_chunks_from_mongo_job.py` | `BuildEditalChunksFromMongoService` (single) | Gera chunks no MongoDB |
| `backfill_edital_chunks_job.py` | `BuildEditalChunksFromMongoService` (multi) | Backfill multi-chunk |
| `embed_edital_chunks_job.py` | `EmbedEditalChunksService` | Calcula embeddings |
| `sync_editais_job.py` | `SyncEditaisService` | Sync por query |
| `validate_mongo_connection_job.py` | `mongo.py` | Ping MongoDB (**CMD padrão do Docker**) |
| `validate_raw_capture_repository_job.py` | `PNCPSearchClient` + `RawCaptureRepository` | Smoke test PNCP → Mongo |
| `validacao.py` | `PNCPSearchClient` + `RawCaptureStore` | Validação com contrato + filesystem |

---

### 12. API — `app/main.py` + `app/api/routes/`

| Rota | Handler | Delega para |
|------|---------|-------------|
| `GET /health` | `health.py` | Retorna `{"status": "ok"}` |
| `POST /editais/sync` | `editais.py` | `SyncEditaisService.run(query)` |
| `POST /editais/backfill-active` | `editais.py` | `BackfillActiveEditaisService.run(start_page, ...)` |

A UI em `web/rag-ui` chama `POST /editais/backfill-active` e tenta `POST /api/chat` (sem backend implementado).

---

### 13. UI — `web/rag-ui/index.html`

Interface estática servida pelo **nginx** (porta 8080 via `compose.yaml`).

- Painel de chat (mock local — sem rota backend)
- Painel de backfill (chama a API)
- Documentação visual do fluxo RAG

---

### 14. Scripts raiz

| Arquivo | Função | Integração |
|---------|--------|------------|
| `discovery.py` | Playwright: descobre URLs XHR/fetch na página PNCP | Standalone (descoberta de API) |
| `get.py` | Parser HTML com BeautifulSoup (cards de edital) | Legado, **não conectado** ao `app/` |
| `teste.py` | Fetch página 1 → salva disco → normaliza → imprime | Smoke test manual |

---

### 15. Infraestrutura

| Arquivo | Função |
|---------|--------|
| `compose.yaml` | `app` (Python) e `chat-ui` (nginx); MongoDB roda no Atlas via `MONGODB_URI` |
| `Dockerfile` | Python 3.12, instala deps, CMD = validação MongoDB |
| `requirements.txt` | Dependências Python |
| `.env` | Variáveis de ambiente (não versionado) |

---

## Collections MongoDB

| Collection | Config (`settings`) | Escrita por | Conteúdo |
|------------|---------------------|-------------|----------|
| `editais_resumo` | `mongodb_editais_collection` | `EditalRepository` | Editais normalizados |
| `edital_chunks` | `mongodb_edital_chunks_collection` | `EditalChunkRepository` | Chunks + embedding opcional |
| `raw_captures` | `mongodb_raw_captures_collection` | `RawCaptureRepository` | Payload bruto da API |
| `sync_runs` | `mongodb_sync_runs_collection` | *(não usado)* | Stub |

---

## Matriz de interações

Legenda: **A → B** = A chama/usa B.

### Fluxo principal (backfill + RAG)

```
backfill_active_editais_job
  └→ BackfillActiveEditaisService
       ├→ AsyncPNCPSearchClient.fetch_page()
       ├→ normalize_search_payload()
       └→ EditalRepository.upsert_many()

build_edital_chunks_from_mongo_job
  └→ BuildEditalChunksFromMongoService
       ├→ EditalRepository.iter_all()
       ├→ build_single_chunk()
       │    ├→ build_single_chunk_text()
       │    └→ count_voyage_tokens()
       └→ EditalChunkRepository.upsert_single_chunks()

embed_edital_chunks_job
  └→ EmbedEditalChunksService
       ├→ EditalChunkRepository.iter_pending_embeddings()
       ├→ VoyageEmbedder.embed_documents()
       └→ EditalChunkRepository.set_embeddings()
```

### API HTTP

```
FastAPI (main.py)
  ├→ GET  /health
  ├→ POST /editais/sync           → SyncEditaisService
  └→ POST /editais/backfill-active → BackfillActiveEditaisService
```

### Validação / testes

```
validate_mongo_connection_job     → mongo.py
validate_raw_capture_repository_job → PNCPSearchClient + RawCaptureRepository
validacao.py                      → PNCPSearchClient + RawCaptureStore
teste.py                          → PNCPSearchClient + RawCaptureStore + normalizer
```

### Dependências transversais

```
collectors, repositories, embeddings, storage  →  settings (config.py)
repositories                                   →  mongo.py
normalizers, chunkers                          →  domain/models.py
```

---

## Diagrama de dependências entre camadas

```
                    ┌─────────────┐
                    │  API / Jobs │  ← pontos de entrada
                    └──────┬──────┘
                           │
                    ┌──────▼──────┐
                    │  Services   │  ← orquestração
                    └──────┬──────┘
           ┌───────────────┼───────────────┐
           │               │               │
    ┌──────▼──────┐ ┌──────▼──────┐ ┌──────▼──────┐
    │ Collectors  │ │ Normalizers │ │  Chunkers   │
    └──────┬──────┘ └──────┬──────┘ └──────┬──────┘
           │               │               │
           │        ┌──────▼──────┐        │
           │        │   Domain    │        │
           │        │   models    │        │
           │        └──────┬──────┘        │
           │               │               │
    ┌──────▼───────────────▼───────────────▼──────┐
    │              Repositories                    │
    └──────────────────────┬───────────────────────┘
                           │
                    ┌──────▼──────┐
                    │  db/mongo   │
                    └──────┬──────┘
                           │
                    ┌──────▼──────┐
                    │   MongoDB   │
                    └─────────────┘

    Embeddings ← usado por EmbedEditalChunksService + chunkers (tokens)
    Storage    ← caminho alternativo (filesystem), usado só em validação
    Config     ← transversal a tudo
```

---

## Lacunas conhecidas

Itens que existem no código mas **não estão completamente integrados** ou têm inconsistências:

| Item | Problema |
|------|----------|
| `SyncEditaisService` | Importa `PncpSearchClient` / `PncpSearchNormalizer` com métodos `fetch()` / `normalize_many()` que **não existem** nos módulos reais (`PNCPSearchClient.fetch_page()`, `normalize_search_payload()`). |
| Dois `BuildEditalChunksFromMongoService` | Mesmo nome de classe em arquivos diferentes (single vs multi-chunk). |
| `replace_chunks_for_edital()` | Chamado em `build_edital_chunks_service.py`, **não definido** em `EditalChunkRepository`. |
| `build_retrieval_text()` | Importado em `edital_chunker.py`, **não definido** em `edital_text_normalizer.py`. |
| `/api/chat` | UI espera essa rota; **não existe** no backend. |
| `fastapi` / `uvicorn` | API existe no código, mas **não estão** em `requirements.txt`. |
| `SyncRunRepository` | Stub — collection configurada mas não usada. |
| Duas estratégias de raw storage | Filesystem (`RawCaptureStore`) e MongoDB (`RawCaptureRepository`) coexistem sem serviço unificado. |

---

## Como executar cada parte

| Objetivo | Como rodar |
|----------|------------|
| Validar MongoDB | `python -m app.jobs.validate_mongo_connection_job` |
| Backfill editais | `python -m app.jobs.backfill_active_editais_job` |
| Gerar chunks | `python -m app.jobs.build_edital_chunks_from_mongo_job` |
| Embeddar chunks | `python -m app.jobs.embed_edital_chunks_job` |
| API HTTP | `uvicorn app.main:app --reload` *(requer instalar fastapi/uvicorn)* |
| UI | `docker compose up chat-ui` → http://localhost:8080 |
| Stack completa | `docker compose up` |

**Importante:** scripts dentro de `app/` devem ser executados a partir da **raiz do projeto** com `python -m app.jobs.<nome>`, não rodando o arquivo `.py` diretamente (isso quebra imports `app.*`).
