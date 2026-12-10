# Ficha — SouGov (ficha de frequência)

**Estado:** dois sensores e um efetor implementados (`src/jarvin/urutu_branco/sougov/`). Os seletores marcados "hipótese" em `navegador.py` precisam ser calibrados na fase 0b.

## Sistema

SouGov.br, ficha de frequência: `https://sougov.sigepe.gov.br/sougov/FichaFrequencia`.

## Via de acesso

Navegador automatizado (Playwright) com perfil persistente em `$JARVIN_DADOS/navegador/sougov`. Não há API pública conhecida para lançamento de ocorrência pelo servidor.

## Autenticação

A pessoa entra pelo gov.br numa janela visível (`jarvin sougov entrar`). O Jarvin nunca recebe nem digita senha. Sessão vencida faz o conector parar com a mensagem para entrar de novo.

## Padrão

Nada vem fixo no código. A pessoa informa, uma vez, em `$JARVIN_DADOS/padrao_frequencia.toml` (modelo em `padrao_frequencia.exemplo.toml`) ou na própria chamada:

| Campo | O que é |
|---|---|
| `dias_semana` | dias em que o padrão se aplica, ex.: `seg,ter` |
| `codigo_de` | ocorrência a inativar |
| `codigo_para` | ocorrência a informar |
| `texto` | motivo da inativação e justificativa da nova ocorrência |

Datas com feriado (F), ponto facultativo (PF) ou outra ocorrência ativa (férias, licença) são puladas, com o motivo.

## Divisão de papéis

| Quem | Faz |
|---|---|
| Pessoa | define o padrão; aprova a minuta com a lista de datas; confere e **assina** a ficha |
| Operador (Jarvin) | lê a ficha; monta o plano; faz os lançamentos aprovados; confere; **avisa quando for para assinar** |

## Sensores

| Nome | O que lê |
|---|---|
| `ficha_frequencia(mes, ano)` | Rótulo e ocorrências ativas de cada dia |
| `plano_frequencia(mes, ano, ...)` | Datas a lançar e a pular, com motivo, segundo o padrão |

## Efetores

| Nome | O que escreve | Salvaguardas |
|---|---|---|
| `aplicar_padrao_frequencia(mes, ano, datas, ...)` | Inativa a ocorrência de origem e informa a de destino nas datas aprovadas | minuta com a lista exata de datas; reconfere a elegibilidade na execução; para na primeira falha; relê e confere no fim; botão "Excluir" bloqueado no código; janela visível; não assina |

## Nível de acesso e dados pessoais

Dado funcional da própria pessoa. O padrão e o HTML gravado por `jarvin sougov inspecionar` ficam em `$JARVIN_DADOS`, fora do repositório, e não vão para ferramenta externa.

## Limite

Nenhuma outra escrita no SouGov. Assinatura e homologação da ficha ficam com a pessoa.
