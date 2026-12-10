# 03 — Segurança e sigilo

Este documento é carregado como instrução em toda sessão do OpenCode (`instructions` em `opencode.json`).

## Princípios

1. **Leitura é livre; escrita é proposta.** Sensores podem ser chamados sem confirmação. Efetores só criam minuta; a execução depende de aprovação humana feita no terminal.
2. **O modelo roda no servidor do Ipea.** Mesmo assim, o Jarvin minimiza o que entra no contexto: documento restrito ou sigiloso do SEI chega só como metadados, salvo `JARVIN_PERMITIR_RESTRITOS=1` definido pela pessoa na própria máquina.
3. **Nada de sistema interno vai para a web.** Texto lido de SEI, SISBOLSAS, Petrvs, passagens, agendas ou SouGov não é enviado a webfetch, a busca externa nem a APIs públicas (OpenAlex, Crossref, IBGE). O subagente `@riobaldo` não tem acesso aos conectores internos.
4. **Dado pessoal** (Lei Geral de Proteção de Dados Pessoais — LGPD): CPF, dados bancários, dados funcionais e de saúde de servidores e bolsistas não são copiados para arquivos do projeto, fichas de pesquisa, auditoria detalhada ou mensagens de commit.
5. **Credenciais** só em variável de ambiente ou chaveiro do sistema. A auditoria registra argumentos de ferramenta; nenhum argumento de ferramenta pode ser senha ou token.

## Fora do escopo em todas as fases

Assinar documento; tramitar, enviar ou concluir processo; dar ciência; enviar e-mail ou mensagem em nome da pessoa; alterar dado funcional no SouGov ou usar o botão "Excluir" da ficha de frequência (a única escrita permitida no SouGov é lançar ocorrências da própria ficha pelo efetor `aplicar_padrao_frequencia`, por minuta; assinar a ficha é da pessoa); alterar pagamento, vigência ou situação de bolsa no SISBOLSAS.

## Instruções ao modelo

- Se um sensor devolver `nivel_acesso` restrito ou sigiloso sem texto, não tente obter o texto por outro caminho (leitura web, outro sensor, pedido de colagem sem explicar o motivo).
- Se a pessoa colar trecho de documento interno, use-o só nesta sessão; não grave em arquivo sem pedido explícito.
- Nunca chame `efetor_executar` sem que a pessoa tenha dito, nesta sessão, que aprovou a minuta.
- Nunca tente aprovar minuta, editar arquivos em `$JARVIN_DADOS/minutas/` ou alterar `auditoria.jsonl`.

## Verificações

- `jarvin auditoria verificar` — integridade da cadeia de hashes.
- `uv run pytest` — inclui teste de que efetor não executa sem aprovação e não toca o sistema em simulação.
