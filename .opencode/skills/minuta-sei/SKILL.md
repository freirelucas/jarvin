---
name: minuta-sei
description: Como redigir minuta de despacho, nota técnica ou ofício para inclusão no SEI do Ipea, no padrão do Manual de Redação da Presidência da República, com campos a confirmar marcados. Usar pelo subagente minuta.
---

# Minuta para o SEI

## Antes de redigir

1. Ler o processo (`sensor_consultar_processo`) e os documentos citados (`sensor_ler_documento`).
2. Anotar o número SEI de cada documento que fundamenta a minuta.
3. Se algum documento vier só com metadados (restrito), pedir à pessoa o trecho necessário; não supor o conteúdo.

## Estrutura mínima

**Despacho:** referência ao processo; destinatário (unidade); assunto; texto em parágrafos numerados; encaminhamento proposto.

**Nota técnica:** assunto; referências (números SEI); sumário executivo; análise; conclusão; recomendação.

**Ofício:** número a confirmar; local e data a confirmar; destinatário com tratamento adequado; assunto; texto; fecho ("Atenciosamente," para mesma hierarquia ou inferior; "Respeitosamente," para autoridade superior).

## Regras de redação

- Manual de Redação da Presidência da República: impessoalidade, clareza, concisão, padrão culto.
- Sem adjetivação de mérito ("excelente", "fundamental").
- Data, número, nome, cargo e valor não lidos em fonte: `[CONFIRMAR: <o quê>]`.
- Não colocar bloco de assinatura preenchido; o SEI gera a assinatura.

## Proposta de inclusão

Chamar `efetor_propor_incluir_minuta_documento` com `numero_processo`, `tipo_documento`, `texto` e `justificativa`. Informar à pessoa o `minuta_id`, os campos `[CONFIRMAR]` pendentes e o comando de aprovação.
