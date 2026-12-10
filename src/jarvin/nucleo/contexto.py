"""Contexto de execucao: diretorio de dados, auditoria, minutas e chaves de seguranca.

Variaveis de ambiente (ver .env.exemplo):
  JARVIN_DADOS              diretorio de dados (padrao: ~/.jarvin)
  JARVIN_SIMULACAO          1 = efetores aprovados nao tocam o sistema real (padrao: 1)
  JARVIN_PERMITIR_RESTRITOS 1 = sensores podem devolver conteudo restrito (padrao: 0)
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from .auditoria import Auditoria
from .minutas import RepositorioMinutas


def _bool(nome: str, padrao: bool) -> bool:
    valor = os.environ.get(nome)
    if valor is None:
        return padrao
    return valor.strip().lower() in ("1", "sim", "true", "yes")


@dataclass
class Contexto:
    dados: Path
    simulacao: bool = True
    permitir_restritos: bool = False
    auditoria: Auditoria = field(init=False)
    minutas: RepositorioMinutas = field(init=False)

    def __post_init__(self) -> None:
        self.dados = Path(self.dados).expanduser()
        self.dados.mkdir(parents=True, exist_ok=True)
        self.auditoria = Auditoria(self.dados / "auditoria.jsonl")
        self.minutas = RepositorioMinutas(self.dados / "minutas", self.auditoria)

    @classmethod
    def do_ambiente(cls) -> "Contexto":
        return cls(
            dados=Path(os.environ.get("JARVIN_DADOS", "~/.jarvin")),
            simulacao=_bool("JARVIN_SIMULACAO", True),
            permitir_restritos=_bool("JARVIN_PERMITIR_RESTRITOS", False),
        )
