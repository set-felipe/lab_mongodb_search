# Fluxo Interno Resumido do App

```mermaid
flowchart TD
    A["PNCP API<br>/api/search"] --> B["Coleta paginada<br>BackfillActiveEditaisService"]
    B --> C["Normalizacao PNCP<br>normalize_search_payload"]
    C --> D["MongoDB Atlas<br>collection editais"]

    D --> E["Geracao de chunk<br>BuildEditalChunksFromMongoService"]
    E --> F["Texto unico por edital<br>build_single_chunk"]
    F --> G["MongoDB Atlas<br>collection edital_chunks"]

    G --> H["Embeddings<br>EmbedEditalChunksService"]
    H --> I["VoyageEmbedder<br>embed_documents"]
    I --> J["Atualiza edital_chunks<br>embedding + metadata"]

    J --> K["Indice vetorial Atlas<br>editais_vector_idx"]
    K --> L["Busca RAG do app<br>Search / Vector / Hybrid"]
    L --> M["LLM responde com base nos docs"]
```

## Pipeline de Ingestao

1. O app consulta o PNCP de forma paginada usando `BackfillActiveEditaisService`.
2. Cada pagina vem do endpoint `/api/search` com `tipos_documento=edital` e `status=recebendo_proposta`.
3. O payload bruto e normalizado por `normalize_search_payload`.
4. Os editais normalizados sao gravados no MongoDB Atlas na collection de editais.
5. O servico `BuildEditalChunksFromMongoService` le os editais do Mongo.
6. Cada edital vira um texto consolidado com `build_single_chunk`.
7. Os chunks sao gravados na collection `edital_chunks`.
8. O servico `EmbedEditalChunksService` busca chunks ainda sem embedding.
9. O `VoyageEmbedder` gera embeddings com `embed_documents`.
10. O MongoDB Atlas recebe o vetor no campo `embedding`, junto com `embedding_model`, `embedding_dimensions` e `embedding_created_at`.
11. O indice vetorial `editais_vector_idx` usa esses embeddings para as buscas semanticas.

## Pipeline de Consulta

1. O usuario pergunta no chat.
2. O Query Planner decide se a busca sera `aggregate`, `search`, `vector` ou `hybrid`.
3. Se for semantica, a query tambem passa pelo `VoyageEmbedder`, agora usando `embed_query`.
4. O MongoDB Atlas executa a busca na collection `edital_chunks`.
5. Os documentos encontrados viram contexto para o LLM responder em modo RAG.

## Arquivos Principais

| Etapa | Arquivo |
|---|---|
| Coleta PNCP | `app/services/backfill_active_editais_service.py` |
| Cliente HTTP PNCP | `app/collectors/pncp_search_async_client.py` |
| Normalizacao | `app/normalizers/pncp_search_normalizer.py` |
| Persistencia de editais | `app/repositories/edital_repository.py` |
| Geracao de chunks | `app/services/build_edital_chunks_from_mongo_service.py` |
| Builder do chunk | `app/chunkers/edital_single_chunk_builder.py` |
| Persistencia de chunks | `app/repositories/edital_chunk_repository.py` |
| Embeddings | `app/services/embed_edital_chunks_service.py` |
| Voyage | `app/embeddings/voyage_embedder.py` |
| Busca Agentic/RAG | `app/agentic_search/executor.py` |
| Resposta do chat | `app/api/routes/chat.py` |

## Comandos

```bash
python -m app.jobs.backfill_active_editais_job
python -m app.jobs.build_edital_chunks_from_mongo_job
python -m app.jobs.embed_edital_chunks_job
```

## Resumo em Uma Frase

O app coleta editais do PNCP, normaliza e salva no Atlas, transforma cada edital em chunk, gera embeddings com Voyage, indexa no MongoDB Atlas e usa esses dados para busca semantica e respostas RAG.
