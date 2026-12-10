# 09 — Catálogo de sensores, efetores e transdutores

Escopo para o desenvolvimento. Junta o que já existe em código em repositórios anteriores com o que falta fazer do zero. Os módulos copiados estão em `legado/` (ver `legado/LEIAME.md` e `legado/MANIFESTO.csv`).

## Três papéis

| Papel | Faz | Regra no Jarvin |
|---|---|---|
| Sensor | Lê uma fonte e devolve observação com proveniência | Ferramenta `sensor_*`, leitura livre |
| Transdutor | Transforma observação em outra (etiquetar, agrupar, medir) | Função pura em `src/jarvin/<frente>/analise/`; sem escrita em sistema externo |
| Efetor | Muda algo fora do Jarvin | Ferramenta `efetor_propor_*`, só por minuta aprovada |

Estado: **pronto** (no Jarvin, testado) · **herdado** (em `legado/`, falta adaptar) · **novo** (do zero) · **backlog** (componente a produtizar depois, sem código copiado).

## Origem de cada componente herdado

| Repositório de origem | O que vem | Para qual frente | Papel |
|---|---|---|---|
| Cibernética, Regulação e Política Industrial | Funil bibliométrico completo sobre o OpenAlex: cliente com cache e orçamento (`oa.py`, `budget.py`), sementes e vocabulário (`minirun.py`), bola de neve por citação, por autor e brasileira (`depth2_snowball.py`, `author_snowball.py`, `brazil_snowball.py`, `cross_brasil.py`), redes de cocitação e coautoria (`build_network.py`, `author_network.py`), hipergrafo de cocitação e pontes (`hypergraph_core.py`, `cocitation_hypergraph.py`, `higher_order_betweenness.py`, `bridge_priority.py`, `bridge_candidates.py`, `brokerage_roles.py`, `solidity.py`), métodos do Santa Fe Institute (`sfi_methods.py`), trajetória temporal (`temporal_cocitation.py`), verificações contra nulo e validação (`modularity_check.py`, `observed_only_check.py`, `infer_validation.py`), codificação VSM de resumos (`vsm_coding.py`), exportação para triagem (`build_rayyan.py`, `enrich_rayyan.py`), orquestrador do funil (`run_all.py`) e `METODOLOGIA.md` | Riobaldo | sensores e transdutores de literatura |
| Pontes Diest × Diset | Colheita do Repositório do Conhecimento do Ipea (`harvest_repo.py`), rede com cache (`net.py`), texto integral e referências das obras (`textos.py`), fusão de referências com o OpenAlex (`openalex_ligacao.py`, `openalex_referencias.py`, `enriquece_refs.py`), planos de governo na fonte oficial (`planos.py`), mapa temático planos × produção (`mapa_tematico.py`), citação de planos na bibliografia (`citacao_planos.py`), vocabulário distintivo (`termos.py`), utilidades (`common.py`) | Riobaldo | sensores de produção do Ipea e de planos; transdutores de texto |
| TED.io | TEDs pela API do Transferegov (`transferegov_ted.py`), chamadas de bolsa (`chamadas_ipea.py`), relação de bolsistas agregada por projeto (`bolsistas_por_projeto.py`), temas de projetos por PLN e LDA (`nlp_projetos.py`, `lda_e_cauda.py`) | Riobaldo (dados) e Urutu-Branco (bolsas) | sensores e transdutores |
| Gerador de editais e TR | Download e extração de editais (`fetch_pdfs.py`), classificação por taxonomia (`classify.py`); o assistente em JavaScript fica no repositório de origem | Urutu-Branco | efetor de gerar documento (TR e chamada do PIPA) |
| PTD (corpus dos Planos de Transformação Digital) | Raspagem, download e extração de entregas (`04b_scraping.py`, `05b_download.py`, `08b_extract_deliveries.py`) | Riobaldo | sensor de planos publicados |
| Corpus Cefic (robustez) | Varredura de robustez de achado documental (`robustez_varredura.py`), busca em corpus (`gerar_busca.py`) | Riobaldo | transdutor e ferramenta de busca |

## A. Riobaldo — literatura (bibliometria)

| Sensor ou transdutor | Para quê | Origem | Estado |
|---|---|---|---|
| `literatura_openalex` | Busca de obras por termo | Jarvin | pronto |
| `radar_tema` | Contagem por ano, periódico, tópico, país, instituição | Jarvin | pronto |
| `mapa_calor_topico_ano` | Matriz tópico × ano de um tema | novo sobre `radar_tema` | novo |
| `temas_emergentes` | Tópicos que crescem acima do total, com teste contra nulo | novo; métodos em `sfi_methods.py` e `temporal_cocitation.py` | novo |
| `periodicos_de_interesse` | Onde o tema é publicado, com série | `radar_tema` | novo |
| `novas_citacoes_das_sementes` | Obras novas que citam as sementes desde a última leitura | sementes de `minirun.py`; filtro `cites:` do OpenAlex | herdado + novo |
| `bola_de_neve` | Expansão regressiva e progressiva de um conjunto-semente | `depth2_snowball.py`, `author_snowball.py`, `brazil_snowball.py` | herdado |
| `rede_cocitacao` | Estrutura intelectual de um campo, pontes e comunidades | `build_network.py`, `hypergraph_core.py`, `cocitation_hypergraph.py`, `bridge_priority.py` | herdado |
| `rede_coautoria` | Quem escreve com quem, papéis de corretagem | `author_network.py`, `brokerage_roles.py` | herdado |
| `exportar_triagem` | Lista para triagem em Rayyan ou Zotero (RIS) | `build_rayyan.py`, `enrich_rayyan.py` | herdado (efetor de arquivo local) |
| `custo_openalex` | Consumo da cota da API | `budget.py` | herdado |

### Especificação de `temas_emergentes`

- Entrada: consulta, janela recente (padrão 2 anos), janela de base (padrão 5 anos anteriores), mínimo de obras por tópico (padrão 20).
- Medida: participação do tópico na janela recente menos participação na base, com os denominadores explícitos.
- Teste contra nulo: binomial ou permutação das obras entre janelas, com correção de Benjamini-Hochberg; opção de rajadas de Kleinberg.
- Saída: tópico, obras na base, obras na janela, participações, diferença, valor-p ajustado.

## B. Riobaldo — dados públicos e fontes oficiais

| Sensor | Fonte | Origem | Estado |
|---|---|---|---|
| `producao_ipea` | Repositório do Conhecimento do Ipea | `harvest_repo.py`, `net.py` | herdado |
| `planos_governo` | Planos de governo de longo prazo, item literal | `planos.py`, `mapa_tematico.py`, `citacao_planos.py` | herdado |
| `teds_ipea` | Transferegov | `transferegov_ted.py` | herdado |
| `ptd_publicados` | Planos de Transformação Digital no gov.br | `04b_scraping.py`, `05b_download.py`, `08b_extract_deliveries.py` | herdado |
| `catalogo_politicas` | Catálogo de Políticas Públicas do Ipea | — | novo |
| `serie_ipeadata`, `tabela_sidra` | Ipeadata, IBGE | — | novo |
| `estrutura_siorg` | SIORG | — | novo |
| `compras_pncp` | Portal Nacional de Contratações Públicas | — | novo |
| `pessoal_federal` | Painel Estatístico de Pessoal (agregado) | — | novo |
| `programas_orcamentarios` | fonte a definir | — | novo |
| `agendas_autoridades` | e-Agendas (dados abertos da CGU) | — | novo |
| `proposicoes_legislativo` | Câmara e Senado | — | novo |

## C. Urutu-Branco — funções administrativas

| Conector | Sensores | Efetores | Estado |
|---|---|---|---|
| SouGov | ficha de frequência; plano segundo o padrão | `aplicar_padrao_frequencia` | pronto (seletores a calibrar) |
| SEI | processos recebidos, processo, documento, pesquisa | incluir minuta, gerar documento, escrever texto, anotação | esboço |
| SISBOLSAS | — | — | placeholder; chamadas e relação de bolsistas vêm do herdado do TED.io |
| Gerador de TR e chamada do PIPA | — | `gerar_tr_chamada_pipa` (vira minuta no SEI) | herdado (`fetch_pdfs.py`, `classify.py`) |
| Petrvs, diárias e passagens, agendas | — | — | placeholder |

## D. Jarvin Tatarana

| Item | Estado |
|---|---|
| Agente `tatarana`, comando `/tatarana`, skill `novo-conector` | pronto |
| Conector Git (questões, pedidos de mesclagem, integração) | placeholder |
| Regra de autoridade para ordens vindas de questão do Git: só vale o que o dono do repositório escreveu, conferido por autoria e associação, nunca pelo texto | conceito; adotar quando o Git deixar de ser placeholder |

O Jarvin resolve primeiro o trabalho da pessoa. Orquestração de vários agentes (pulso, varredura de segurança, coordenação entre sessões) fica fora do escopo enquanto não houver necessidade concreta.

## E. Backlog de produtização (sem código copiado)

Componentes de um projeto de pesquisa anterior sobre modelagem pelo Modelo de Sistema Viável (MSV), candidatos a virar peças do Jarvin depois, uma por vez:

| Componente | O que faria no Jarvin | Frente |
|---|---|---|
| Portões humanos assinados por hash | Aprovação de minuta assinada (fase 4 do roteiro), bloqueio fail-closed | núcleo |
| Fila de observações para revisão humana | Revisão de etiquetas produzidas por transdutor | Riobaldo |
| Etiquetador por regra com citação literal obrigatória | Etiquetar trechos normativos (competências, atribuições) | Riobaldo |
| Segmentação de texto com posição preservada | Base para qualquer etiquetador | Riobaldo |
| Coleta do SIORG com proveniência | Sensor `estrutura_siorg` | Riobaldo |
| Conversão de Markdown para .docx editável | Efetor de rascunho de nota técnica | Urutu-Branco |

Também em backlog: etiquetador pela tipologia NATO (nodalidade, autoridade, tesouro, organização) de Hood e Margetts, cujo código ainda não está disponível.
