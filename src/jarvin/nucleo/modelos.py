"""Modelos de dados comuns a todos os conectores.

Observacao: o que um sensor devolve.
Minuta: uma acao proposta por um efetor, que so executa depois de aprovada.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


def agora() -> datetime:
    return datetime.now(timezone.utc)


def novo_id(prefixo: str) -> str:
    return f"{prefixo}-{uuid.uuid4().hex[:12]}"


class NivelAcesso(str, Enum):
    """Nivel de acesso da informacao, na nomenclatura do SEI."""

    publico = "publico"
    restrito = "restrito"
    sigiloso = "sigiloso"
    desconhecido = "desconhecido"


class Observacao(BaseModel):
    """Registro devolvido por um sensor."""

    id: str = Field(default_factory=lambda: novo_id("obs"))
    conector: str
    sensor: str
    capturada_em: datetime = Field(default_factory=agora)
    referencia: str = ""  # ex.: numero do processo, DOI, nome do repositorio
    resumo: str = ""
    dados: dict[str, Any] = Field(default_factory=dict)
    nivel_acesso: NivelAcesso = NivelAcesso.desconhecido


class EstadoMinuta(str, Enum):
    proposta = "proposta"
    aprovada = "aprovada"
    rejeitada = "rejeitada"
    executada = "executada"
    simulada = "simulada"
    falhou = "falhou"
    expirada = "expirada"


class Minuta(BaseModel):
    """Acao de escrita proposta por um efetor.

    Ciclo: proposta -> aprovada (por pessoa, fora do modelo) -> executada.
    Nenhum efetor executa sem passar por este ciclo.
    """

    id: str = Field(default_factory=lambda: novo_id("min"))
    conector: str
    efetor: str
    parametros: dict[str, Any]
    justificativa: str
    criada_em: datetime = Field(default_factory=agora)
    validade_horas: int = 24
    estado: EstadoMinuta = EstadoMinuta.proposta
    aprovada_por: str | None = None
    aprovada_em: datetime | None = None
    resultado: dict[str, Any] | None = None

    def expirou(self, momento: datetime | None = None) -> bool:
        momento = momento or agora()
        return momento > self.criada_em + timedelta(hours=self.validade_horas)
