# Tutorial Resumido da Aplicacao

Este projeto coleta editais do PNCP, salva os dados no MongoDB Atlas, transforma os editais em chunks, gera embeddings com Voyage e permite consultar tudo por uma interface RAG com Query Planner.

## 1. O Que A Aplicacao Faz

```mermaid
flowchart TD
    A["PNCP"] --> B["Coleta de editais"]
    B --> C["Normalizacao"]
    C --> D["MongoDB Atlas: editais"]
    D --> E["Geracao de chunks"]
    E --> F["MongoDB Atlas: edital_chunks"]
    F --> G["Embeddings Voyage"]
    G --> H["Indice vetorial Atlas"]

    I["Usuario pergunta no chat"] --> J["Query Understanding"]
    J --> K["Query Planner"]
    K --> L["MongoDB Atlas"]
    L --> M["Documentos encontrados"]
    M --> N["Resposta RAG"]
```

O primeiro fluxo prepara os dados. O segundo fluxo usa esses dados para responder perguntas.

## 2. Arquivos Mais Importantes

| Parte | Arquivo |
|---|---|
| Configuracao | `app/core/config.py` |
| API principal | `app/main.py` |
| Chat RAG | `app/api/routes/chat.py` |
| Busca agentic | `app/api/routes/agentic_search.py` |
| Coleta PNCP | `app/services/backfill_active_editais_service.py` |
| Normalizacao PNCP | `app/normalizers/pncp_search_normalizer.py` |
| Chunks | `app/services/build_edital_chunks_from_mongo_service.py` |
| Embeddings | `app/services/embed_edital_chunks_service.py` |
| Voyage | `app/embeddings/voyage_embedder.py` |
| Query Understanding | `app/agentic_search/query_understanding.py` |
| Query Planner | `app/agentic_search/planner.py` |
| Pipelines MongoDB | `app/agentic_search/builders.py` |
| Frontend | `web/rag-ui/index.html` |

## 3. Configurando O Ambiente

Copie o arquivo de exemplo:

```bash
cp .env.example .env
```

No Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Depois preencha no `.env`:

```env
MONGODB_URI=mongodb+srv://...
VOYAGE_API_KEY=...
OPENAI_API_KEY=...
```

O `.env` nao deve ir para o Git. Ele ja esta no `.gitignore`.

## 4. Subindo A Aplicacao

Com Docker Compose:

```bash
docker compose up --build
```

URLs principais:

```text
Frontend: http://localhost:8080
Backend:  http://localhost:8000
Health:   http://localhost:8000/health
```

As portas podem ser ajustadas no `.env`:

```env
API_PORT=8000
CHAT_UI_PORT=8080
```

## 5. Preparando Os Dados

Rode os jobs nesta ordem:

```bash
python -m app.jobs.backfill_active_editais_job
python -m app.jobs.build_edital_chunks_from_mongo_job
python -m app.jobs.embed_edital_chunks_job
```

| Comando | O que faz |
|---|---|
| `backfill_active_editais_job` | Busca editais ativos no PNCP e grava no Atlas |
| `build_edital_chunks_from_mongo_job` | Le editais e cria chunks em `edital_chunks` |
| `embed_edital_chunks_job` | Gera embeddings com Voyage e atualiza os chunks |

Depois disso, o indice vetorial do Atlas precisa apontar para:

```env
AGENTIC_VECTOR_INDEX=editais_vector_idx
```

## 6. Como A Pergunta Vira Busca

Quando o usuario pergunta:

```text
editais de educacao de Sao Paulo
```

O arquivo `query_understanding.py` separa:

```python
filters = {"uf": "SP"}
remaining_text = "editais de educacao"
search_terms = []
```

Depois o planner decide:

```python
query_type = "vector"
```

Isso significa: busca semantica com filtro dentro do `$vectorSearch`.

Tipos de busca:

| Tipo | Quando acontece |
|---|---|
| `aggregate` | Contagens, rankings, agrupamentos |
| `filter_only` | So filtro estruturado, sem texto semantico |
| `search` | Termo exato, como numero de edital |
| `vector` | Busca semantica, com ou sem filtros |
| `hybrid` | Termo textual exato + busca semantica |

## 7. Parametros Que Voce Pode Ajustar

### MongoDB

```env
MONGODB_URI=
MONGODB_DB_NAME=pncp
MONGODB_EDITAIS_COLLECTION=editais_resumo
MONGODB_EDITAL_CHUNKS_COLLECTION=edital_chunks
```

Use `MONGODB_URI` para apontar para o Atlas. A busca principal usa `MONGODB_EDITAL_CHUNKS_COLLECTION`.

### PNCP

```env
PNCP_BASE_URL=https://pncp.gov.br
PNCP_SEARCH_PATH=/api/search/
DEFAULT_PAGE_SIZE=10
HTTP_TIMEOUT=30
```

`DEFAULT_PAGE_SIZE` controla o tamanho padrao das paginas. O backfill ativo usa `page_size=10` no servico atual.

### Embeddings

```env
VOYAGE_API_KEY=
EMBEDDING_MODEL_NAME=voyage-4
EMBEDDING_OUTPUT_DIMENSION=1024
EMBEDDING_BATCH_SIZE=16
```

Se trocar o modelo ou a dimensao, o indice vetorial do Atlas precisa estar compativel.

### Query Planner E RAG

```env
OPENAI_API_KEY=
OPENAI_PLANNER_MODEL=gpt-4o-mini
OPENAI_RESPONDER_MODEL=gpt-4o-mini
AGENTIC_RESULT_LIMIT=10
```

O app usa OpenAI em dois momentos:

1. Query Planner: decide como buscar no MongoDB.
2. RAG Responder: resume os documentos encontrados.

`AGENTIC_RESULT_LIMIT` controla o limite padrao de documentos retornados.

### Indices Do Atlas

```env
AGENTIC_SEARCH_INDEX=editais_search
AGENTIC_VECTOR_INDEX=editais_vector_idx
```

`AGENTIC_VECTOR_INDEX` deve ser o nome do indice vetorial criado no Atlas para o campo `embedding`.

#### Indice Vetorial Atual

Este e o modelo usado quando a aplicacao gera embeddings fora do MongoDB, com o job:

```bash
python -m app.jobs.embed_edital_chunks_job
```

Nesse modo, cada documento em `edital_chunks` precisa ter o campo:

```text
embedding
```

Exemplo de indice vetorial no Atlas:

```json
{
  "fields": [
    {
      "type": "vector",
      "path": "embedding",
      "numDimensions": 1024,
      "similarity": "cosine"
    },
    {
      "type": "filter",
      "path": "uf"
    },
    {
      "type": "filter",
      "path": "municipio_nome"
    },
    {
      "type": "filter",
      "path": "orgao_cnpj"
    },
    {
      "type": "filter",
      "path": "orgao_nome"
    },
    {
      "type": "filter",
      "path": "modalidade_licitacao_nome"
    },
    {
      "type": "filter",
      "path": "situacao_nome"
    },
    {
      "type": "filter",
      "path": "data_publicacao_pncp"
    },
    {
      "type": "filter",
      "path": "edital_id"
    }
  ]
}
```

Esse e o formato ideal para o modo antigo do fluxo:

```text
chunk_text -> Voyage no backend -> campo embedding -> Atlas Vector Search
```

#### Indice Com Auto Embedding

No MongoDB mais novo, o Atlas pode gerar o embedding automaticamente a partir do texto. Nesse caso, o indice aponta para o `chunk_text` usando `autoEmbed`.

Exemplo:

```json
{
  "fields": [
    {
      "type": "autoEmbed",
      "modality": "text",
      "path": "chunk_text",
      "model": "voyage-4"
    },
    {
      "type": "filter",
      "path": "uf"
    },
    {
      "type": "filter",
      "path": "municipio_nome"
    },
    {
      "type": "filter",
      "path": "orgao_nome"
    },
    {
      "type": "filter",
      "path": "data_publicacao_pncp"
    },
    {
      "type": "filter",
      "path": "modalidade_licitacao_nome"
    }
  ]
}
```

Esse formato representa o fluxo novo:

```text
chunk_text -> Atlas autoEmbed com voyage-4 -> Vector Search
```

Para comparar os dois modos na demo:

| Modo | Onde o embedding e gerado | Campo usado |
|---|---|---|
| Atual/manual | Backend Python com `VoyageEmbedder` | `embedding` |
| Novo/autoEmbed | MongoDB Atlas | `chunk_text` |

## 8. Testando O Query Understanding

Use:

```bash
python teste2.py
```

Esse teste mostra como o app interpreta exemplos de prompt:

```text
filters
remaining_text
search_terms
```

Ele e util para entender se uma pergunta vai virar filtro, busca semantica ou termo exato.

## 9. Endpoints Uteis

| Endpoint | Uso |
|---|---|
| `POST /editais/backfill-active` | Dispara coleta de editais ativos |
| `POST /agentic-search/plan` | Retorna so o plano da query |
| `POST /agentic-search/search` | Retorna plano, pipeline e docs |
| `POST /api/chat` | Executa busca e gera resposta RAG |

Exemplo de payload:

```json
{
  "question": "editais de educacao de Sao Paulo",
  "use_llm_planner": true,
  "limit": 5
}
```

## 10. Onde Ajustar Comportamentos

| Quero ajustar | Onde mexer |
|---|---|
| Estados e aliases | `UF_MAP` em `query_understanding.py` |
| Modalidades | `MODALIDADE_MAP` em `query_understanding.py` |
| Decisao `vector/search/hybrid` | `planner.py` |
| Campos permitidos | `validator.py` |
| Pipeline MongoDB | `builders.py` |
| Prompt do planner | `_build_prompt` em `planner.py` |
| Prompt da resposta RAG | `build_rag_answer` em `chat.py` |
| Visual da tela | `web/rag-ui/index.html` |

## 11. Checklist Para Demo

1. `.env` preenchido com MongoDB Atlas, Voyage e OpenAI.
2. `editais_vector_idx` criado no Atlas.
3. Jobs de coleta, chunks e embeddings executados.
4. `docker compose up --build` rodando.
5. Abrir `http://localhost:8080`.
6. Testar perguntas como:

```text
editais de educacao
editais de educacao de Sao Paulo
Edital 021/2026
pregoes eletronicos para merenda escolar em 2026
```

## Resumo

A aplicacao pega dados do PNCP, prepara esses dados no MongoDB Atlas com embeddings da Voyage e usa um fluxo agentic para transformar perguntas em pipelines MongoDB. A resposta final e gerada por RAG usando apenas os documentos recuperados.
