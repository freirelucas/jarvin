# 00 — Visão

## Propósito

O Jarvin dá ao pesquisador do Instituto de Pesquisa Econômica Aplicada (Ipea) um assistente que:

- **lê** os sistemas em que o trabalho acontece (processos no Sistema Eletrônico de Informações — SEI, bolsas no SISBOLSAS, correio e agenda, SouGov, repositórios Git) por meio de **sensores**;
- **age** nesses sistemas por meio de **efetores**, sempre na forma de minuta aprovada por uma pessoa;
- **pesquisa** literatura científica, corpus próprio, dados públicos e web, com fonte em toda afirmação.

Ele roda dentro do OpenCode, com o modelo DeepSeek hospedado no servidor do Ipea.

## Porta de entrada e três frentes

O Jarvin é a porta de entrada (o agente `jarvin` entende o pedido e encaminha) e a arquitetura base (núcleo, minutas, auditoria, vigia, registro dos servidores). Sobre ele:

| Frente | Faz | Servidores |
|---|---|---|
| Jarvin Urutu-Branco | funções administrativas | `urutu-sei`, `urutu-sougov`, `urutu-petrvs`, `urutu-passagens`, `urutu-agendas`, `urutu-bolsas` |
| Jarvin Riobaldo | funções de pesquisa | `riobaldo-literatura`, `riobaldo-dados` |
| Jarvin Tatarana | desenvolve o próprio Jarvin nas três frentes | `tatarana-git` e agente `tatarana` |

O Riobaldo integra, sempre que possível, o Catálogo de Políticas Públicas do Ipea e as fontes acadêmicas disponíveis como skills, servidores MCP e conectores.

Os três nomes são do protagonista de *Grande Sertão: Veredas*, de João Guimarães Rosa: Riobaldo, o nome do narrador; Tatarana, a alcunha do começo da vida armada; Urutu-Branco, o nome de quando assume a chefia do bando.

## Vocabulário

| Termo | Significado no projeto |
|---|---|
| Sensor | Ferramenta que lê um sistema e devolve uma observação. Não altera nada. |
| Efetor | Ação de escrita em um sistema. Só existe como proposta de minuta até a aprovação humana. |
| Minuta | Registro de uma ação proposta: conector, efetor, parâmetros, justificativa, estado. |
| Conector | Conjunto de sensores e efetores de um sistema, exposto como servidor MCP (Model Context Protocol). |
| Vigia | Serviço que lê sensores em intervalos fixos, fora de sessão, e registra mudanças como eventos. |
| Auditoria | Registro somente de acréscimo, encadeado por hash, de toda leitura e toda ação. |

## Relação com o OpenJarvis

O OpenJarvis (Stanford, licença Apache 2.0) organiza um assistente pessoal em cinco primitivas. O Jarvin adota o mesmo recorte, adaptado:

| Primitiva do OpenJarvis | No Jarvin |
|---|---|
| Intelligence (catálogo de modelos) | DeepSeek no servidor do Ipea, declarado em `opencode.json` |
| Engine (execução do modelo) | OpenCode, que chama a API compatível com OpenAI do servidor interno |
| Agents (sob demanda, agendados, contínuos) | Agentes do OpenCode (`.opencode/agents/`) para uso sob demanda; vigia para leitura agendada |
| Tools & Memory (ferramentas, conectores, memória) | Servidores MCP por conector; corpus local; auditoria e minutas em `$JARVIN_DADOS` |
| Learning (rastros para melhorar o sistema) | Fora do escopo inicial; a auditoria guarda o rastro que permitiria isso depois |

Decisão em aberto (fase 3 do roteiro): usar o próprio OpenJarvis como motor do vigia, aproveitando seu agente contínuo e o suporte a servidores MCP externos, ou manter o vigia mínimo deste repositório.

## O que o Jarvin não faz

Assinar, tramitar, concluir processo, dar ciência, enviar mensagem em nome da pessoa, alterar dado funcional ou de bolsa. Exceção delimitada: lançar ocorrências da própria ficha de frequência no SouGov, por minuta aprovada. Essas ações ficam fora do escopo em todas as fases.
