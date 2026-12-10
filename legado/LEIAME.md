# legado/ — código herdado de repositórios anteriores

Cópia de módulos de outros repositórios, para consulta e adaptação. **Nada aqui é importado pelo Jarvin.** Para usar um módulo: adaptá-lo ao contrato (`docs/02-contrato-conector.md`), levar para `src/jarvin/<frente>/`, escrever testes sem rede e marcar no `docs/09-catalogo-sensores-efetores.md` que saiu de "herdado" para "pronto".

`MANIFESTO.csv` registra, para cada arquivo: repositório de origem, commit, caminho, número de linhas, 16 primeiros caracteres do SHA-256 e se a cópia foi alterada (só para trocar endereço de contato por variável de ambiente ou marcador).

| Pasta | Origem | Frente | O que trazer dali |
|---|---|---|---|
| `cibernetica-regula-o-politica-industrial/` | funil bibliométrico sobre o OpenAlex | Riobaldo | bola de neve, cocitação, hipergrafo, pontes, temporal, testes contra nulo, exportação para triagem |
| `pontes-diest-diset/` | produção do Ipea e planos de governo | Riobaldo | colheita do Repositório do Conhecimento, texto e referências, fusão com o OpenAlex, planos, vocabulário |
| `TED.io/` | TEDs, chamadas e bolsistas | Riobaldo e Urutu-Branco | Transferegov, chamadas de bolsa, relação de bolsistas agregada, temas de projetos |
| `gerador_editais-e-TR/` | TR e chamada do PIPA | Urutu-Branco | extração e classificação de editais |
| `PTD/` | Planos de Transformação Digital | Riobaldo | raspagem, download e extração |
| `corpus-cefic-robustez/` | corpus de atos | Riobaldo | varredura de robustez, busca |

Critérios: só código, nenhum dado; nenhum endereço de contato, credencial ou caminho local.
