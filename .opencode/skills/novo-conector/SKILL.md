---
name: novo-conector
description: Passo a passo para criar ou preencher um conector do Jarvin (sensores e efetores) a partir de placeholder, com ficha, código, testes e configuração do OpenCode. Usar ao implementar SEI, SISBOLSAS, correio, SouGov, Git ou qualquer conector novo.
---

# Novo conector

## 1. Ficha antes do código

Preencher `docs/conectores/<nome>.md` com a pessoa usuária. Campos obrigatórios:

| Campo | Pergunta |
|---|---|
| Sistema | Nome, endereço, quem administra |
| Via de acesso | API oficial, API não documentada, leitura da interface web, arquivo exportado |
| Autenticação | Login próprio, gov.br, SSO institucional, certificado, chave de API |
| Sensores | O que ler, com que frequência, para quê |
| Efetores | Que escrita, sempre em forma reversível ou de rascunho |
| Nível de acesso | Público, restrito, sigiloso, dado pessoal (Lei Geral de Proteção de Dados Pessoais) |
| Evidência | Documento, saída de `jarvin ... sondar` ou confirmação da TI que sustenta a via escolhida |

Sem a ficha preenchida e aceita pela pessoa, não implementar.

## 2. Código

Arquivo `src/jarvin/<frente>/<nome>/servidor.py` (frente: `urutu_branco`, `riobaldo` ou `tatarana`):

```python
from jarvin.nucleo.conector import NaoImplementado, ServidorConector

conector = ServidorConector("<frente>-<nome>")

@conector.sensor
def itens_pendentes(limite: int = 20) -> dict:
    """Lista itens pendentes do usuário no <sistema>."""
    ...
    return {"fonte": "<sistema>", "total_devolvido": n, "itens": [...]}

@conector.efetor
def criar_rascunho(alvo: str, texto: str) -> dict:
    """Cria rascunho em <alvo>, sem publicar."""
    ...

if __name__ == "__main__":
    conector.rodar()
```

- Parâmetros só `str`, `int`, `float`, `bool`. Lista vira texto separado por vírgula; filtro composto vira parâmetros separados.
- Cliente HTTP em módulo próprio (`cliente.py`) que aceite `transporte: httpx.BaseTransport | None` para teste.
- Marcar `nivel_acesso` quando o sistema informar; na dúvida, `desconhecido` e sem texto integral.

## 3. Registro

- Registrar o servidor em `src/jarvin/registro.py` (CLI, vigia e testes leem dali).

- Em `opencode.json`, bloco `<frente>-<nome>` em `mcp` (frente: urutu, riobaldo ou tatarana) e a entrada correspondente em `src/jarvin/registro.py` com `"enabled": true`.
- Variáveis novas em `.env.exemplo`, sem valor.

## 4. Testes

- Um teste por sensor, com `httpx.MockTransport` e resposta gravada (sem dado real de pessoa).
- Um teste de efetor confirmando que não executa sem aprovação e que em simulação não chama o cliente.
- `uv run pytest` sem falha.

## 5. Entrega

Relatar: via adotada e a evidência; sensores e efetores implementados; o que segue em `NaoImplementado`; perguntas abertas acrescentadas em `docs/07-perguntas-abertas.md`.
