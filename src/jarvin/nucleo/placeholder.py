"""Fabrica de conector placeholder: um sensor e um efetor genericos, sem implementacao.

Serve para SISBOLSAS, correio e agenda, SouGov e Git enquanto a via de acesso,
os sensores e os efetores de cada sistema nao forem definidos com a pessoa usuaria.
O preenchimento segue a skill .opencode/skills/novo-conector/SKILL.md.
"""

from __future__ import annotations

from jarvin.nucleo.conector import NaoImplementado, ServidorConector


def criar_placeholder(nome: str, sistema: str, ficha: str) -> ServidorConector:
    conector = ServidorConector(nome)
    pendente = (
        f"Conector {sistema} e placeholder. Antes de implementar, preencher {ficha} "
        "com a pessoa usuaria: via de acesso, sensores, efetores e nivel de acesso dos dados."
    )

    def placeholder_sensor(consulta: str = "") -> dict:
        raise NaoImplementado(pendente)

    def placeholder_efetor(descricao_da_acao: str) -> dict:
        raise NaoImplementado(pendente)

    placeholder_sensor.__doc__ = f"[PLACEHOLDER] Sensor generico do {sistema}. Ainda nao le nada."
    placeholder_efetor.__doc__ = f"[PLACEHOLDER] Efetor generico do {sistema}. Ainda nao escreve nada."

    conector.sensor(placeholder_sensor)
    conector.efetor(placeholder_efetor)
    return conector
