# Agentic Search

## Fluxo

```mermaid
flowchart TD
  U["Usuario"] --> P["Planner por regra ou OpenAI barato"]
  P --> V["Plan validator"]
  V --> B["Mongo query builder seguro"]
  B --> A["Aggregate"]
  B --> S["Atlas Search"]
  B --> VS["Vector Search"]
  B --> H["Hybrid + RRF"]
  A --> R["Resultados"]
  S --> R
  VS --> R
  H --> R
```

## Endpoints

```http
POST /agentic-search/plan
POST /agentic-search/search
```

Payload:

```json
{
  "question": "Pregoes eletronicos para fanfarras em 2026 no Parana",
  "use_llm_planner": false,
  "limit": 10
}
```

Por padrao, `use_llm_planner=false` usa regras locais para economizar chamadas. Se `OPENAI_API_KEY` estiver configurada, `use_llm_planner=true` ativa o planner barato com `OPENAI_PLANNER_MODEL`.

## Garantias

- O LLM nao executa queries.
- O LLM nao escolhe collection.
- Pipelines arbitrarios vindos do LLM nao sao executados.
- O backend valida filtros, operacoes e campos permitidos.
- Atlas Search e Vector Search possuem fallback controlado.

## Exemplos

Pergunta:

```text
Quantos editais existem no Parana?
```

Plano:

```json
{
  "intent": "aggregate_question",
  "query_type": "aggregate",
  "filters": {"uf": "PR"},
  "semantic_query": "",
  "search_terms": [],
  "aggregate_pipeline": [{"operation": "count", "group_by": null}],
  "limit": 10
}
```

Pipeline:

```json
[
  {"$match": {"uf": "PR"}},
  {"$count": "total"}
]
```

Pergunta:

```text
Qual municipio possui mais pregoes eletronicos?
```

Pipeline:

```json
[
  {"$match": {"modalidade_licitacao_nome": "Pregão - Eletrônico"}},
  {"$group": {"_id": "$municipio_nome", "total": {"$sum": 1}}},
  {"$sort": {"total": -1}},
  {"$limit": 10}
]
```

Pergunta:

```text
Pregoes eletronicos para fanfarras em 2026 no Parana
```

Plano esperado:

```json
{
  "query_type": "hybrid",
  "filters": {
    "uf": "PR",
    "modalidade_licitacao_nome": "Pregão - Eletrônico",
    "data_publicacao_pncp": {
      "$gte": "2026-01-01T00:00:00Z",
      "$lt": "2027-01-01T00:00:00Z"
    }
  },
  "semantic_query": "Pregoes eletronicos para fanfarras em 2026 no Parana"
}
```
