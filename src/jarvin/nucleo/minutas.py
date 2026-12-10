"""Repositorio de minutas: um arquivo JSON por minuta.

A aprovacao acontece pela linha de comando (`jarvin minutas aprovar <id>`),
executada por uma pessoa. O modelo de linguagem nao tem ferramenta para aprovar.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .auditoria import Auditoria
from .modelos import EstadoMinuta, Minuta, agora


class MinutaNaoEncontrada(LookupError):
    pass


class TransicaoInvalida(RuntimeError):
    pass


class RepositorioMinutas:
    def __init__(self, diretorio: Path, auditoria: Auditoria):
        self.diretorio = Path(diretorio)
        self.diretorio.mkdir(parents=True, exist_ok=True)
        self.auditoria = auditoria

    def _arquivo(self, minuta_id: str) -> Path:
        return self.diretorio / f"{minuta_id}.json"

    def salvar(self, minuta: Minuta) -> None:
        self._arquivo(minuta.id).write_text(minuta.model_dump_json(indent=2), encoding="utf-8")

    def obter(self, minuta_id: str) -> Minuta:
        arquivo = self._arquivo(minuta_id)
        if not arquivo.exists():
            raise MinutaNaoEncontrada(minuta_id)
        minuta = Minuta.model_validate_json(arquivo.read_text(encoding="utf-8"))
        if minuta.estado in (EstadoMinuta.proposta, EstadoMinuta.aprovada) and minuta.expirou():
            minuta.estado = EstadoMinuta.expirada
            self.salvar(minuta)
            self.auditoria.registrar("sistema", "minuta_expirada", minuta.id)
        return minuta

    def listar(self, estado: EstadoMinuta | None = None) -> list[Minuta]:
        minutas = [self.obter(a.stem) for a in sorted(self.diretorio.glob("min-*.json"))]
        return [m for m in minutas if estado is None or m.estado == estado]

    def propor(self, conector: str, efetor: str, parametros: dict[str, Any], justificativa: str) -> Minuta:
        minuta = Minuta(conector=conector, efetor=efetor, parametros=parametros, justificativa=justificativa)
        self.salvar(minuta)
        self.auditoria.registrar("modelo", "minuta_proposta", minuta.id,
                                 {"conector": conector, "efetor": efetor, "parametros": parametros})
        return minuta

    def aprovar(self, minuta_id: str, por: str) -> Minuta:
        minuta = self.obter(minuta_id)
        if minuta.estado != EstadoMinuta.proposta:
            raise TransicaoInvalida(f"minuta {minuta_id} esta '{minuta.estado.value}', nao 'proposta'")
        minuta.estado = EstadoMinuta.aprovada
        minuta.aprovada_por = por
        minuta.aprovada_em = agora()
        self.salvar(minuta)
        self.auditoria.registrar(por, "minuta_aprovada", minuta.id)
        return minuta

    def rejeitar(self, minuta_id: str, por: str, motivo: str = "") -> Minuta:
        minuta = self.obter(minuta_id)
        if minuta.estado not in (EstadoMinuta.proposta, EstadoMinuta.aprovada):
            raise TransicaoInvalida(f"minuta {minuta_id} esta '{minuta.estado.value}'")
        minuta.estado = EstadoMinuta.rejeitada
        self.salvar(minuta)
        self.auditoria.registrar(por, "minuta_rejeitada", minuta.id, {"motivo": motivo})
        return minuta

    def concluir(self, minuta: Minuta, estado: EstadoMinuta, resultado: dict[str, Any]) -> Minuta:
        minuta.estado = estado
        minuta.resultado = resultado
        self.salvar(minuta)
        self.auditoria.registrar("sistema", f"minuta_{estado.value}", minuta.id, resultado)
        return minuta
