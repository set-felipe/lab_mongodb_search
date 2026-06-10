# Fluxo do App: Agentic Search + RAG

Este app tem dois usos separados de LLM:

- **LLM 1: Query Planner**: interpreta a pergunta e decide como consultar o MongoDB.
- **LLM 2: RAG Responder**: usa os documentos retornados pelo MongoDB para gerar uma resposta em linguagem natural.

O MongoDB Atlas é a fonte principal de dados. A aplicação não usa cache de plano, resultado ou embedding.

## Visão Geral

```mermaid
flowchart TD
    U["Usuário faz pergunta no chat"] --> F["Frontend: web/rag-ui"]
    F --> C["POST /api/chat"]

    C --> S["AgenticSearchService.search"]
    S --> QU["Query Understanding"]
    QU --> P["LLM 1: Query Planner OpenAI"]
    P --> V["Validação do plano"]

    V --> D{"query_type"}

    D -->|aggregate| A["MongoDB aggregate pipeline"]
    D -->|filter_only| FO["MongoDB $match + $project"]
    D -->|search| AS["MongoDB Atlas Search $search"]
    D -->|vector| VE["Voyage embed_query"]
    D -->|hybrid| HY["Voyage embed_query"]

    VE --> VS["MongoDB Vector Search $vectorSearch"]
    HY --> RF["MongoDB $rankFusion com $search + $vectorSearch"]

    A --> R["Documentos/resultados retornados"]
    FO --> R
    AS --> R
    VS --> R
    RF --> R

    R --> CTX["Monta contexto RAG com até 6 docs"]
    CTX --> L2["LLM 2: RAG Responder OpenAI"]
    L2 --> ANS["Resposta final com resumo, pontos interessantes e refs [Doc N]"]

    ANS --> F
    R --> DOCS["Modal Docs: documentos encontrados"]
    P --> FLOW["Painel Fluxo da Query"]
    V --> FLOW
    R --> FLOW
```

## Fluxo da Busca

1. O usuário digita uma pergunta no chat.
2. O frontend chama `/api/chat`.
3. O backend chama `AgenticSearchService.search`.
4. `query_understanding.py` extrai:
   - filtros estruturados;
   - texto semântico restante;
   - sinais como UF, modalidade e ano.
5. O Query Planner com OpenAI gera um plano JSON.
6. O plano passa por validação para impedir campos e operações fora do contrato.
7. O backend monta um pipeline MongoDB controlado.
8. O MongoDB Atlas executa a busca.
9. Os documentos retornados são enviados ao RAG Responder.
10. O chat mostra a resposta e o modal `Docs` mostra os documentos usados.

## Tipos de Query

| Tipo | Quando usar | Execução |
|---|---|---|
| `aggregate` | Contagem, ranking, agrupamento | `aggregate()` |
| `filter_only` | Só filtros estruturados | `$match` |
| `search` | Termo exato, número de edital, órgão, município | `$search` |
| `vector` | Tema semântico amplo, ex: educação | `$vectorSearch` |
| `hybrid` | Termo textual exato + tema semântico | `$rankFusion` |

## Exemplo

Pergunta:

```text
editais de educação
```

Plano esperado:

```json
{
  "intent": "semantic_search",
  "query_type": "vector",
  "filters": {},
  "semantic_query": "editais de educação",
  "search_terms": [],
  "aggregate_pipeline": []
}
```

Execução:

```text
Pergunta -> Voyage embed_query -> MongoDB $vectorSearch -> docs -> OpenAI RAG Responder
```

## Fluxo Vector Com Filtro

Pergunta:

```text
editais de educação no Paraná
```

Plano esperado:

```json
{
  "intent": "filtered_semantic_search",
  "query_type": "vector",
  "filters": {
    "uf": "PR"
  },
  "semantic_query": "editais de educação",
  "search_terms": [],
  "aggregate_pipeline": []
}
```

Execução:

```text
Pergunta -> Query Planner -> Voyage embed_query -> MongoDB $vectorSearch com filter -> docs -> OpenAI RAG Responder
```

## Componentes Principais

| Camada | Arquivo | Papel |
|---|---|---|
| Frontend | `web/rag-ui/index.html` | Chat, painel de fluxo e modal de documentos |
| Chat API | `app/api/routes/chat.py` | Orquestra busca + resposta RAG |
| Search API | `app/api/routes/agentic_search.py` | Expõe plano e busca agentic |
| Query Planner | `app/agentic_search/planner.py` | Usa OpenAI para gerar plano JSON |
| Query Understanding | `app/agentic_search/query_understanding.py` | Extrai filtros e texto semântico |
| Validação | `app/agentic_search/validator.py` | Sanitiza plano antes de executar |
| Builders | `app/agentic_search/builders.py` | Cria pipelines MongoDB |
| Executor | `app/agentic_search/executor.py` | Executa aggregation no Atlas |
| Embeddings | `app/embeddings/voyage_embedder.py` | Vetoriza queries com Voyage |
| MongoDB | Atlas | Executa `$search`, `$vectorSearch`, `$rankFusion` |

## Índices

Configuração atual:

```env
MONGODB_URI=mongodb+srv://...
MONGODB_DB_NAME=pncp
MONGODB_EDITAL_CHUNKS_COLLECTION=edital_chunks
AGENTIC_SEARCH_INDEX=editais_search
AGENTIC_VECTOR_INDEX=editais_vector_idx
```

O índice vetorial usado pelo app é:

```text
editais_vector_idx
```

## Resposta RAG

Depois que o MongoDB retorna documentos, o backend monta contexto com até 6 documentos e chama o segundo LLM.

Formato pedido ao modelo:

```text
Resumo:
Pontos interessantes:
Documentos mais relevantes:
```

A resposta deve citar documentos como:

```text
[Doc 1], [Doc 2], [Doc 3]
```

## Observabilidade na Tela

O painel **Fluxo da query** mostra:

- prompt enviado;
- entendimento da query;
- plano do Query Planner;
- pipeline MongoDB;
- documentos recuperados;
- resposta final.

O botão **Docs** abre os documentos retornados pela última busca.
