# 06 — Roteiro

Fase atual: **0**. Atualizar esta linha ao concluir cada fase.

## Fase 0 — Ambiente e investigação

- [ ] `uv sync --extra dev` e `uv run pytest` passam na máquina do Ipea.
- [ ] Confirmar versão do OpenCode (`opencode --version`) e ajustar o formato de `mcp` em `opencode.json` se for série 2.
- [ ] Confirmar endereço, identificador do modelo e se o DeepSeek interno aceita chamada de ferramenta; ajustar o bloco `provider` (ou removê-lo, se já configurado globalmente).
- [ ] Teste de fumaça: no OpenCode, agente `jarvin`, pedir "busque no OpenAlex obras sobre viable system model em administração pública desde 2022". Esperado: chamada a `riobaldo-literatura_sensor_literatura_openalex` e lista com DOI.
- [ ] Teste de minuta: pedir uma ação ao placeholder do SISBOLSAS. Esperado: minuta criada, `efetor_executar` recusado antes de `jarvin minutas aprovar`, "simulada" depois.
- [ ] `jarvin sei sondar <url>` e registro da saída em `docs/conectores/sei.md`.
- [ ] Respostas da TI para `docs/07-perguntas-abertas.md`, itens 1 a 5.

## Fase 0b — SouGov, ficha de frequência

- [ ] `uv sync --extra web` e `uv run playwright install chromium` na estação.
- [ ] `jarvin sougov entrar`; `jarvin sougov inspecionar --mes <m> --ano <a>`; calibrar em `navegador.py` os seletores marcados "hipótese" (expandir o dia, ler as ocorrências ativas) contra o HTML gravado.
- [ ] Padrão gravado em `$JARVIN_DADOS/padrao_frequencia.toml`; `sensor_plano_frequencia` do mês anterior bate com a ficha vista na tela.
- [ ] Uma execução com `JARVIN_SIMULACAO=1`; depois uma data real, com a pessoa olhando a janela; só então o mês.

## Fase 1b — Pausa para a herança

Antes de escrever sensor novo, aproveitar o que existe (`docs/09`, `legado/`):
- [ ] Funil bibliométrico (`legado/cibernetica-…`): adaptar `oa.py` e a bola de neve como sensores do Riobaldo, com cache em `$JARVIN_DADOS`.
- [ ] Adaptar `producao_ipea` (Repositório do Conhecimento), `teds_ipea` e `chamadas_bolsa_ipea` ao contrato.
- [ ] Radar bibliográfico: `mapa_calor_topico_ano`, `temas_emergentes` (com teste contra nulo), `novas_citacoes_das_sementes`.
- [ ] Transdutores em `src/jarvin/riobaldo/analise/`: vocabulário distintivo, rede de cocitação, temas de projetos. Componentes do backlog (`docs/09`, seção E) só um por vez, com decisão registrada.
- [ ] Efetor `gerar_tr_chamada_pipa` a partir do gerador de editais.
- [ ] Para cada item: decidir se adapta o herdado ou reescreve, e registrar a decisão no catálogo.

## Fase 1 — Pesquisa e Git (sem dado interno)

- [ ] Extração de texto de PDF e DOCX no corpus local.
- [ ] Sensores Crossref e Ipeadata.
- [ ] Conector Git implementado a partir do placeholder (sensores: questões e pedidos de mesclagem abertos, últimos commits; efetor: rascunho de comentário em questão). Serve de exemplo completo para os demais.
- [ ] Critério de aceite de `05-pesquisa.md`.

## Fase 2 — Sensores do SEI

- [ ] Via de acesso escolhida com evidência.
- [ ] `processos_recebidos`, `consultar_processo`, `ler_documento`, `pesquisar` implementados, com regra de restritos e testes com respostas gravadas e anonimizadas.
- [ ] Uma semana de uso só de leitura antes da fase 4.

## Fase 3 — Vigia

- [ ] Decisão registrada: vigia próprio ou OpenJarvis (`monitor_operative`) como motor.
- [ ] Vigia rodando em máquina definida (item 6 das perguntas abertas), lendo `processos_recebidos`.
- [ ] Notificação: canal a definir (placeholder hoje imprime no terminal).

## Fase 4 — Efetores do SEI

- [ ] Aprovação assinada (HMAC) no lugar do arquivo simples.
- [ ] `incluir_minuta_documento` e `registrar_anotacao` com `JARVIN_SIMULACAO=0` só para o conector SEI, depois de dez execuções simuladas conferidas pela pessoa.

## Fase 5 — Demais conectores

SISBOLSAS, correio e agenda: cada um começa pela ficha em `docs/conectores/`, preenchida com a pessoa.
