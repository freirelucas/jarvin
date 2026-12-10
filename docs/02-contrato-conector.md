# 02 — Contrato de conector

Implementação: `src/jarvin/nucleo/conector.py`. Verificação: `tests/test_nucleo.py`.

## Sensor

```python
@conector.sensor
def processos_recebidos(unidade: str = "", limite: int = 50) -> dict:
    """Lista processos recebidos na unidade."""
```

- Vira a ferramenta `sensor_processos_recebidos`.
- Parâmetros só de tipo simples (`str`, `int`, `float`, `bool`).
- Devolve `dict` com, sempre que houver: `fonte`, `referencia`, `total_devolvido`, `nivel_acesso` e os itens.
- Cada chamada é registrada na auditoria com os argumentos.
- `NaoImplementado` vira `{"erro": "nao_implementado", "mensagem": ...}`, que o agente repassa sem inventar dado.

## Efetor

```python
@conector.efetor
def incluir_minuta_documento(numero_processo: str, tipo_documento: str, texto: str) -> dict:
    """Inclui documento em minuta, sem assinatura."""
```

Gera para o modelo:

| Ferramenta | Faz |
|---|---|
| `efetor_propor_incluir_minuta_documento(..., justificativa)` | Cria minuta "proposta". Não toca o sistema. |
| `efetor_executar(minuta_id)` | Executa se a minuta estiver "aprovada", for deste conector e estiver na validade. |
| `efetor_consultar_minuta(minuta_id)` | Mostra a minuta. |

A função decorada é o **executor**: só roda dentro de `efetor_executar`, nunca na proposta.

Critérios para um efetor ser aceito no projeto:

1. A ação é reversível ou é rascunho (minuta de documento, anotação, rótulo, rascunho de mensagem).
2. A ação não está na lista de fora do escopo (`AGENTS.md`, regra 2).
3. O executor devolve identificador do que criou, para a pessoa conferir no sistema.

## Observação e Minuta

Modelos em `src/jarvin/nucleo/modelos.py`. `NivelAcesso` segue a nomenclatura do SEI: público, restrito, sigiloso, mais `desconhecido`.
