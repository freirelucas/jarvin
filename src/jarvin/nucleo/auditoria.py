"""Registro de auditoria em arquivo JSONL, somente acrescimo, com encadeamento por hash.

Cada linha guarda o hash da linha anterior. Alterar ou apagar uma linha
quebra a cadeia, e `verificar()` aponta onde.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .modelos import agora

HASH_INICIAL = "0" * 64


def _hash(conteudo: dict[str, Any]) -> str:
    bruto = json.dumps(conteudo, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(bruto.encode("utf-8")).hexdigest()


class Auditoria:
    def __init__(self, caminho: Path):
        self.caminho = Path(caminho)
        self.caminho.parent.mkdir(parents=True, exist_ok=True)

    def _ultimo_hash(self) -> str:
        if not self.caminho.exists():
            return HASH_INICIAL
        ultimo = HASH_INICIAL
        with self.caminho.open(encoding="utf-8") as f:
            for linha in f:
                if linha.strip():
                    ultimo = json.loads(linha)["hash"]
        return ultimo

    def registrar(self, ator: str, acao: str, alvo: str, detalhe: dict[str, Any] | None = None) -> dict[str, Any]:
        registro = {
            "momento": agora().isoformat(),
            "ator": ator,
            "acao": acao,
            "alvo": alvo,
            "detalhe": detalhe or {},
            "hash_anterior": self._ultimo_hash(),
        }
        registro["hash"] = _hash(registro)
        with self.caminho.open("a", encoding="utf-8") as f:
            f.write(json.dumps(registro, ensure_ascii=False, default=str) + "\n")
        return registro

    def verificar(self) -> tuple[bool, int | None]:
        """Devolve (True, None) se a cadeia esta integra; senao (False, numero_da_linha)."""
        if not self.caminho.exists():
            return True, None
        anterior = HASH_INICIAL
        with self.caminho.open(encoding="utf-8") as f:
            for numero, linha in enumerate(f, start=1):
                if not linha.strip():
                    continue
                registro = json.loads(linha)
                informado = registro.pop("hash")
                if registro["hash_anterior"] != anterior or _hash(registro) != informado:
                    return False, numero
                anterior = informado
        return True, None
