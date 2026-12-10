# Ficha — SEI (Sistema Eletrônico de Informações)

## Sistema

SEI do Ipea. Desenvolvido pelo Tribunal Regional Federal da 4ª Região (TRF4), cedido a órgãos públicos. Endereço: `[CONFIRMAR]`. Administração: `[CONFIRMAR área de TI]`.

## Vias de acesso candidatas

| Via | Como funciona | Requisito | Leitura | Escrita |
|---|---|---|---|---|
| API REST do mod-wssei | Módulo usado pelo aplicativo móvel do SEI; login com usuário, senha e órgão | módulo instalado e ativo no SEI do Ipea | sim | sim, no limite das permissões do usuário |
| Leitura da interface web | Sessão autenticada do usuário, navegação automatizada (Playwright) | nenhum da TI; frágil a mudanças de tela e a login único (SSO) | sim | possível, desaconselhada |
| Web services SOAP | Interface oficial de integração | cadastro do sistema e endereço IP autorizado pela administração do SEI | sim | sim |

A pessoa escolheu investigar as duas primeiras; SOAP fica registrado como alternativa institucional.

## Fase 0 — o que verificar

1. `jarvin sei sondar https://<sei-do-ipea>` — os caminhos do mod-wssei respondem? (hipóteses de caminho em `src/jarvin/conectores/sei/sondagem.py`)
2. O login do SEI do Ipea passa por SSO? Se sim, a leitura web precisa de outra estratégia.
3. Ler o código de referência `mcp-seipro` (licença MIT; API REST mod-wssei v2 com leitura web opcional) para confirmar rotas e autenticação. Reaproveitar código só com atribuição da licença.

## Sensores previstos

`processos_recebidos`, `consultar_processo`, `ler_documento`, `pesquisar`.

## Efetores previstos

`incluir_minuta_documento` (documento interno sem assinatura), `registrar_anotacao`.

## Nível de acesso

Processos e documentos podem ser públicos, restritos ou sigilosos. Regra do conector: sem `JARVIN_PERMITIR_RESTRITOS=1`, documento restrito ou sigiloso devolve só número, tipo, data e unidade.

## Evidência

`[preencher com a saída da sondagem e a confirmação da TI]`
