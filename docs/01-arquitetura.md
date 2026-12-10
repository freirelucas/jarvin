# 01 — Arquitetura

![Arquitetura do Jarvin](arquitetura.svg)

## Duas formas de uso, uma camada de conectores

1. **Sessão no OpenCode.** A pessoa conversa com o agente `jarvin`, que encaminha para `@urutu-branco`, `@riobaldo` ou o agente `tatarana`. O OpenCode sobe cada conector como servidor MCP local (`uv run jarvin servidor <nome>`, stdio) e expõe as ferramentas como `<frente>-<conector>_sensor_*` e `<frente>-<conector>_efetor_*`.
2. **Vigia.** Processo separado (`jarvin vigia rodar`) que importa os mesmos conectores e chama os sensores diretamente, sem passar pelo modelo. Grava eventos em `eventos.jsonl`. Não propõe nem executa efetor.

Os conectores são escritos uma vez e servem às duas formas.

## Ciclo de um efetor

![Ciclo de um efetor](ciclo-efetor.svg)

```
modelo ──efetor_propor_X(parâmetros, justificativa)──► minuta "proposta"
pessoa ──jarvin minutas aprovar <id> (terminal)───────► minuta "aprovada"
modelo ──efetor_executar(minuta_id)───────────────────► executor chamado
                                                         ├─ JARVIN_SIMULACAO=1 → "simulada"
                                                         ├─ sucesso → "executada"
                                                         └─ erro → "falhou"
```

Travas, em camadas:

1. O modelo não tem ferramenta de aprovação; `opencode.json` nega `jarvin minutas aprovar*` no terminal do agente.
2. `efetor_executar` recusa minuta que não esteja `aprovada`, que seja de outro conector ou que tenha passado da validade (24 horas por padrão).
3. Permissão `ask` do OpenCode em `efetor_propor_*` e `efetor_executar`: a pessoa confirma cada chamada na tela.
4. Simulação ligada por padrão.
5. Auditoria encadeada por hash (`jarvin auditoria verificar`).

Risco residual conhecido: as minutas ficam em arquivos JSON em `$JARVIN_DADOS/minutas/`. Um agente com permissão de edição fora do projeto poderia alterá-los. Mitigação atual: `edit: ask`. Mitigação prevista na fase 4: aprovação assinada (HMAC com chave que só o terminal da pessoa conhece).

## Dados locais (`$JARVIN_DADOS`, padrão `~/.jarvin`)

| Arquivo | Conteúdo |
|---|---|
| `auditoria.jsonl` | Toda leitura de sensor, proposta, aprovação, rejeição e execução |
| `minutas/min-*.json` | Uma minuta por arquivo |
| `eventos.jsonl` | Mudanças detectadas pelo vigia |
| `vigia_estado.json` | Hash da última leitura de cada sensor vigiado |
| `corpus.sqlite` | Índice local de documentos (SQLite FTS5) |

## Modelo

DeepSeek no servidor do Ipea, por API compatível com OpenAI (`@ai-sdk/openai-compatible`). Problemas conhecidos do OpenCode com o provedor DeepSeek, que orientam o desenho:

- esquemas de ferramenta MCP com `$ref`/`$defs` causam erro → parâmetros planos, verificados em teste;
- versões recentes tiveram erro no reenvio de `reasoning_content` em chamadas de ferramenta → se ocorrer, desligar o modo de raciocínio do modelo para o agente `jarvin` e registrar a versão do OpenCode em `docs/07-perguntas-abertas.md`.

## Formato do `opencode.json`

O arquivo usa o formato da série 1.x (`"mcp": { "<nome>": {...}, "enabled": true }`). A documentação mais recente do OpenCode mostra o formato `"mcp": { "servers": { ... } }` com `"disabled"`. Conferir a versão instalada no Ipea (`opencode --version`) e ajustar na fase 0.
