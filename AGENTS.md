# AGENTS.md — regras para quem desenvolve o Jarvin

Este arquivo é lido pelo OpenCode em toda sessão neste repositório. Vale para o modelo (DeepSeek) e para pessoas.

## O que é o projeto

Jarvin é um assistente para o trabalho de pesquisa e gestão no Ipea. Ele lê sistemas por **sensores** e age neles por **efetores**. O Jarvin é a porta de entrada e a arquitetura base (núcleo, minutas, auditoria, vigia). Sobre ela há três frentes:

| Frente | Código | Faz |
|---|---|---|
| **Jarvin Urutu-Branco** | `src/jarvin/urutu_branco/` | Funções administrativas: SEI, SouGov, Petrvs, diárias e passagens, agendas, SISBOLSAS |
| **Jarvin Riobaldo** | `src/jarvin/riobaldo/` | Funções de pesquisa: literatura, corpus, Ipeadata, fontes oficiais, SIORG, compras, pessoal, planos, programas, Catálogo de Políticas Públicas |
| **Jarvin Tatarana** | `src/jarvin/tatarana/` e agente `tatarana` | Desenvolve o próprio Jarvin: novas funcionalidades e conectores nas três frentes |

Cada conector é um servidor MCP registrado em `src/jarvin/registro.py`, com nome `<frente>-<conector>` (ex.: `urutu-sei`, `riobaldo-dados`). O **vigia** (`src/jarvin/vigia/`) lê sensores fora de sessão e registra mudanças.

A arquitetura toma como referência o OpenJarvis (Stanford, Apache 2.0). Ver `docs/00-visao.md` e `docs/01-arquitetura.md`.

Antes de qualquer tarefa, ler `docs/06-roteiro.md` para saber em que fase o projeto está. Antes de escrever sensor, transdutor ou efetor novo, conferir em `docs/09-catalogo-sensores-efetores.md` se já existe código herdado em `legado/`.

## Regras que não se negociam

1. **Efetor nunca executa sem aprovação humana.** Todo efetor passa por `ServidorConector.efetor` (`src/jarvin/nucleo/conector.py`): o modelo propõe uma minuta, a pessoa aprova pela linha de comando (`jarvin minutas aprovar <id>`), e só então `efetor_executar` age. Não criar ferramenta MCP que aprove minuta. Não criar atalho que escreva em sistema externo fora desse ciclo.
2. **Fora do escopo, em qualquer fase:** assinar documento, tramitar ou enviar processo, concluir processo, dar ciência, enviar e-mail em nome da pessoa, alterar dado funcional no SouGov, usar o botão "Excluir" da ficha de frequência, alterar pagamento ou vigência de bolsa. Única escrita permitida no SouGov: lançar ocorrências da própria ficha de frequência pelo efetor `aplicar_padrao_frequencia`, segundo padrão informado pela pessoa, sempre por minuta; a assinatura da ficha é da pessoa. Se uma tarefa pedir isso, parar e registrar em `docs/07-perguntas-abertas.md`.
3. **Sigilo.** Documento restrito ou sigiloso do SEI não tem o texto devolvido por sensor, salvo `JARVIN_PERMITIR_RESTRITOS=1`. Conteúdo de sistema interno nunca vai para ferramenta de web (webfetch, busca externa, OpenAlex). Ver `docs/03-seguranca-e-sigilo.md`.
4. **Credenciais** só por variável de ambiente ou chaveiro do sistema. Nunca em código, teste, log, auditoria ou mensagem de erro. Nunca versionar `.env`.
5. **Auditoria.** Todo sensor e todo efetor registram em `auditoria.jsonl` pelo núcleo. Não escrever nesse arquivo por outro caminho.
6. **Simulação é o padrão.** `JARVIN_SIMULACAO=1` até a pessoa decidir o contrário para um conector específico.

## Regras técnicas

- Python 3.11 ou superior, gerenciado com `uv`. SDK MCP `mcp>=1.12,<2` (API `FastMCP`).
- **Parâmetros de ferramenta MCP: só `str`, `int`, `float`, `bool`, com valor padrão quando opcionais.** Nada de modelo Pydantic aninhado, `dict`, `list` ou `Optional` em parâmetro: geram `$ref`/`$defs`/`anyOf` no esquema JSON, e o provedor DeepSeek no OpenCode falha com `$ref`/`$defs`. O núcleo recusa parâmetro fora desses tipos e o teste `test_nomes_e_esquemas_planos` confere.
- Nome de ferramenta: `sensor_<verbo_ou_objeto>` ou `efetor_propor_<acao>`. O núcleo aplica o prefixo; a função leva só o nome curto.
- Toda ferramenta tem docstring em português dizendo o que lê ou faz, em uma ou duas frases. A docstring vira a descrição que o modelo vê.
- Sensor devolve `dict` serializável em JSON, com campos em português e, sempre que houver, `fonte`, `referencia` e `total_devolvido`.
- Código em esboço lança `NaoImplementado` com mensagem que aponta o documento ou a fase pendente.
- Testes em `tests/`, sem rede: usar `httpx.MockTransport`. Rodar `uv run pytest` antes de concluir qualquer tarefa.
- Novo conector: seguir `.opencode/skills/novo-conector/SKILL.md`.

## Redação

- Português do Brasil, registro sóbrio. Sem anglicismo quando houver termo corrente em português.
- Sigla por extenso na primeira ocorrência de cada documento.
- Relatório de tarefa: o que foi feito, o que o teste mostra, o que ficou pendente. Sem autoelogio e sem parágrafo de "o que isso significa".
- Afirmação sobre sistema do Ipea (endereço, módulo instalado, versão) só com evidência: saída de comando, documento ou confirmação da pessoa. Sem evidência, escrever como hipótese e registrar em `docs/07-perguntas-abertas.md`.

## Mapa do repositório

```
opencode.json            provedor, servidores MCP, permissões
.opencode/agents/        jarvin e tatarana (primários); urutu-branco, riobaldo e minuta (subagentes)
.opencode/skills/        novo-conector, fichamento-com-fonte, minuta-sei, sougov-frequencia
.opencode/commands/      /estado, /pesquisa, /ponto, /tatarana
src/jarvin/nucleo/       modelos, contrato de conector, minutas, auditoria, contexto, placeholder
src/jarvin/registro.py   nome de cada servidor MCP -> módulo
src/jarvin/urutu_branco/ sei (esboço), sougov (ficha de frequência), petrvs, passagens, agendas, sisbolsas (placeholders)
src/jarvin/riobaldo/     literatura (OpenAlex e corpus local, implementados), dados_publicos (esboço)
src/jarvin/tatarana/     git (placeholder)
src/jarvin/vigia/        leitura periódica de sensores
legado/                  código herdado de outros repositórios, só consulta (ver docs/09)
docs/                    visão, arquitetura, contrato, segurança, conectores, pesquisa, roteiro, catálogo
```
