<div align="center">

# Jarvin

**Assistente de trabalho para pesquisadores do Ipea, operado no OpenCode com o modelo DeepSeek do servidor do instituto.**

Lê sistemas por **sensores** · age neles por **efetores**, sempre por minuta aprovada por pessoa · pesquisa com fonte em toda afirmação

`Python 3.11` · `MCP` · `OpenCode` · `25 testes sem rede` · arquitetura de referência: [OpenJarvis](https://openjarvis.stanford.edu/)

</div>

---

## Arquitetura

<p align="center"><img src="docs/arquitetura.svg" alt="Arquitetura do Jarvin: a pessoa usa o OpenCode com o DeepSeek do Ipea; o Jarvin é a porta de entrada e encaminha para três frentes sobre um núcleo comum" width="100%"></p>

O **Jarvin** é a porta de entrada e a arquitetura base. Sobre o mesmo núcleo trabalham três frentes:

| Frente | Para quê | Sistemas e fontes |
|---|---|---|
| **Jarvin Urutu-Branco** | funções administrativas | SEI, SouGov, Petrvs (PGD), diárias e passagens, agendas, SISBOLSAS |
| **Jarvin Riobaldo** | funções de pesquisa | OpenAlex, corpus local, Ipeadata, SIDRA, SIORG, compras públicas, pessoal, planos, programas, Catálogo de Políticas Públicas, produção do Ipea, TEDs, e-Agendas |
| **Jarvin Tatarana** | desenvolve o próprio Jarvin | código das três frentes, conectores novos, adaptação do código herdado em `legado/` |

Cada conector é um servidor MCP com nome `<frente>-<conector>` (por exemplo `urutu-sei`, `riobaldo-dados`), registrado em [`src/jarvin/registro.py`](src/jarvin/registro.py).

## Sensores, efetores e a minuta

| | Sensor | Efetor |
|---|---|---|
| Faz | lê um sistema ou uma fonte | escreve num sistema |
| Ferramenta | `sensor_*` | `efetor_propor_*` e `efetor_executar` |
| Permissão | livre | só depois de aprovação humana |
| Exemplo | `riobaldo-literatura_sensor_radar_tema` | `urutu-sougov_efetor_propor_aplicar_padrao_frequencia` |

<p align="center"><img src="docs/ciclo-efetor.svg" alt="Ciclo de um efetor: propor, minuta, aprovação no terminal, execução e conferência" width="100%"></p>

Travas, em camadas: o modelo não tem ferramenta de aprovação e o terminal nega `jarvin minutas aprovar` ao agente; `efetor_executar` recusa minuta não aprovada, de outro conector ou vencida; o OpenCode pede confirmação na tela; a simulação vem ligada por padrão; toda leitura e toda ação vão para um registro encadeado por hash.

**Fora do alcance, em qualquer fase:** assinar, tramitar ou concluir processo, enviar mensagem em nome da pessoa, alterar dado funcional ou de bolsa. No SouGov, a única escrita é lançar ocorrências da própria ficha de frequência.

## Começar

```bash
git clone https://github.com/freirelucas/jarvin && cd jarvin
cp .env.exemplo .env            # preencher e carregar no shell
uv sync --extra dev
uv run pytest                   # 25 testes, sem rede
opencode                        # abre no agente jarvin
```

Para o SouGov: `uv sync --extra web`, `uv run playwright install chromium`, `jarvin sougov entrar` (o login é seu, numa janela visível; o Jarvin nunca vê a senha) e o seu padrão em `$JARVIN_DADOS/padrao_frequencia.toml` (modelo em `padrao_frequencia.exemplo.toml`).

### O que pedir

| Você escreve | Quem atende | O que acontece |
|---|---|---|
| `/estado` | Jarvin | resumo de processos recebidos, eventos do vigia e minutas pendentes |
| `/ponto` | Urutu-Branco | aplica ao mês anterior o padrão que você definiu; minuta; você aprova; o operador lança e avisa quando for para assinar |
| `/pesquisa viable system model na administração pública` | Riobaldo | fichamento com fonte, a partir do corpus, do OpenAlex e de fontes oficiais |
| "Quantas obras sobre cibernética organizacional por ano desde 2000?" | Riobaldo | `sensor_radar_tema` agrupado por ano |
| `/tatarana adaptar a colheita do Repositório do Conhecimento` | Tatarana | adapta o módulo herdado ao contrato, com testes, e atualiza o catálogo |

### Aprovar uma ação

```bash
jarvin minutas listar --estado proposta
jarvin minutas ver <id>
jarvin minutas aprovar <id>     # pede "sim" digitado
jarvin auditoria verificar      # confere a cadeia de hashes
```

## Estado

| Frente | Implementado | Esboço | Placeholder |
|---|---|---|---|
| Urutu-Branco | SouGov (ficha de frequência: 2 sensores, 1 efetor) | SEI (4 sensores, 4 efetores) | Petrvs, passagens, agendas, SISBOLSAS |
| Riobaldo | OpenAlex (busca; radar por ano, periódico, tópico, país, instituição), corpus local | 11 sensores de dados públicos | — |
| Tatarana | agente, skills, comandos, catálogo, testes | — | Git |

Fase atual: **0** (ambiente e investigação). Roteiro em [`docs/06-roteiro.md`](docs/06-roteiro.md), com a fase 1b reservada para aproveitar o código herdado.

## Estrutura

```
opencode.json              provedor, servidores MCP, permissões
AGENTS.md                  regras para quem desenvolve (lidas pelo OpenCode)
.opencode/agents/          jarvin, tatarana · urutu-branco, riobaldo, minuta
.opencode/skills/          novo-conector, fichamento-com-fonte, minuta-sei, sougov-frequencia
.opencode/commands/        /estado /ponto /pesquisa /tatarana
src/jarvin/nucleo/         contrato, minutas, auditoria, contexto
src/jarvin/urutu_branco/   sei, sougov, petrvs, passagens, agendas, sisbolsas
src/jarvin/riobaldo/       literatura, dados_publicos
src/jarvin/tatarana/       git
src/jarvin/vigia/          leitura agendada de sensores
legado/                    49 módulos de 6 repositórios, só consulta (MANIFESTO.csv)
docs/                      visão, arquitetura, contrato, segurança, conectores, pesquisa, roteiro, catálogo
tests/                     sem rede
```

## Documentação

| Documento | Conteúdo |
|---|---|
| [`00-visao`](docs/00-visao.md) | propósito, vocabulário, relação com o OpenJarvis |
| [`01-arquitetura`](docs/01-arquitetura.md) | componentes, ciclo do efetor, dados locais, cuidados com o DeepSeek |
| [`02-contrato-conector`](docs/02-contrato-conector.md) | como se escreve sensor e efetor |
| [`03-seguranca-e-sigilo`](docs/03-seguranca-e-sigilo.md) | sigilo, dados pessoais, fora do escopo |
| [`04-conectores`](docs/04-conectores.md) | estado e ficha de cada conector |
| [`05-pesquisa`](docs/05-pesquisa.md) | frentes de pesquisa e critério de aceite |
| [`06-roteiro`](docs/06-roteiro.md) | fases com itens verificáveis |
| [`07-perguntas-abertas`](docs/07-perguntas-abertas.md) | o que depende do Ipea |
| [`09-catalogo-sensores-efetores`](docs/09-catalogo-sensores-efetores.md) | inventário: herdado, novo, conceito |

## Princípios

1. Leitura é livre; escrita é proposta.
2. Conteúdo de sistema interno não sai para a web.
3. Número com fonte e denominador; tendência só com teste contra nulo.
4. Antes de escrever código novo, conferir o que já existe em `legado/`.

---

<sub>Projeto em fase inicial; não é sistema oficial do Ipea.</sub>
