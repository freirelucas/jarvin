# 04 — Conectores

| Frente | Servidor | Estado | Ficha | Via de acesso |
|---|---|---|---|---|
| Urutu-Branco | `urutu-sei` | esboço: sensores e quatro efetores declarados | `conectores/sei.md` | a decidir na fase 0: API REST do mod-wssei ou leitura da interface web |
| Urutu-Branco | `urutu-sougov` | ficha de frequência: 2 sensores e 1 efetor; seletores a calibrar | `conectores/sougov.md` | navegador automatizado com sessão do gov.br aberta pela pessoa |
| Urutu-Branco | `urutu-petrvs` | placeholder | `conectores/petrvs.md` | a levantar (o PGD tem API de dados do órgão central) |
| Urutu-Branco | `urutu-passagens` | placeholder | `conectores/passagens.md` | a levantar |
| Urutu-Branco | `urutu-agendas` | placeholder | `conectores/agendas.md` | a levantar |
| Urutu-Branco | `urutu-bolsas` | placeholder | `conectores/sisbolsas.md` | a levantar |
| Riobaldo | `riobaldo-literatura` | em uso: OpenAlex (busca e radar), corpus local | `05-pesquisa.md` | APIs públicas |
| Riobaldo | `riobaldo-dados` | esboço: 11 sensores declarados | `09-catalogo-sensores-efetores.md` | APIs públicas, a confirmar uma a uma |
| Tatarana | `tatarana-git` | placeholder | `conectores/git.md` | API do GitHub e do GitLab |

Placeholder: o servidor sobe, expõe `sensor_placeholder_sensor` e `efetor_propor_placeholder_efetor`, e ambos respondem `nao_implementado`. Serve para o OpenCode já enxergar o conector e para o desenvolvimento seguir a skill `novo-conector`.

Inventário de sensores, efetores e transdutores herdados de outros projetos: `09-catalogo-sensores-efetores.md`.

Ordem de preenchimento proposta: SEI (fase 2), Git (fase 1, baixo risco, serve de modelo), demais quando houver acesso confirmado (fase 5).
