# 05 — Subcomponente de pesquisa

Jarvin Riobaldo: servidores MCP `riobaldo-literatura` (`src/jarvin/riobaldo/literatura/`) e `riobaldo-dados` (`src/jarvin/riobaldo/dados_publicos/`), subagente `@riobaldo` (`.opencode/agents/riobaldo.md`) e o comando `/pesquisa`.

## Quatro frentes

| Frente | Ferramenta | Estado |
|---|---|---|
| Literatura científica | `sensor_literatura_openalex` | implementado (API do OpenAlex; `OPENALEX_EMAIL` e `OPENALEX_CHAVE` opcionais) |
| | `sensor_radar_tema` | implementado: contagem por ano, periódico, tópico, país ou instituição; mapa de calor e temas emergentes especificados em `09-catalogo-sensores-efetores.md` |
| | Crossref, SciELO, Lattes | pela web por enquanto; candidatos a sensor na fase 1 |
| Corpus próprio | `sensor_corpus_local` + `jarvin corpus indexar <pasta>` | implementado para .txt e .md (SQLite FTS5, ordenação BM25, sem acento) |
| | PDF e DOCX | fase 1: extrair texto antes de indexar |
| | busca semântica | fase posterior, se a busca por termos se mostrar insuficiente em teste com perguntas reais |
| Dados públicos | `riobaldo-dados`: Ipeadata, SIDRA, SIORG, compras, pessoal, planos, programas, Catálogo de Políticas Públicas, produção do Ipea, TEDs, e-Agendas | esboço; endereços de API a confirmar |
| | Portal da Transparência | exige chave de API; fase 1 |
| Web | `webfetch` do OpenCode | regras no agente `@riobaldo` |

## Regras

- Entrega no formato da skill `fichamento-com-fonte`.
- Nenhuma referência que não tenha sido devolvida por ferramenta na sessão.
- Pergunta que envolva documento interno: o `@riobaldo` recebe só a pergunta reformulada em termos genéricos, nunca o texto do documento.

## Critério de aceite da fase 1

Dez perguntas reais do trabalho da pessoa, respondidas pelo `/pesquisa`. Para cada uma, a pessoa marca: fontes pertinentes (sim/não), alguma referência inexistente ou errada (sim/não). Fase aceita com zero referência inexistente.
