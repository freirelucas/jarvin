"""Vigia: le sensores em intervalos fixos, fora de uma sessao do OpenCode, e registra mudancas.

Configuracao em vigia.toml (ver vigia.exemplo.toml). Para cada leitura:
  * chama o sensor no proprio processo (sem passar pelo modelo);
  * calcula o hash do resultado e compara com a leitura anterior;
  * se mudou, grava um evento em $JARVIN_DADOS/eventos.jsonl.

O vigia so le. Ele nunca propoe nem executa efetores; quem age e a pessoa,
numa sessao do OpenCode, a partir dos eventos.

Alternativa a avaliar na fase 3: usar o agente continuo do OpenJarvis
(monitor_operative) apontando para estes mesmos servidores MCP.
"""

from __future__ import annotations

import asyncio
import hashlib
import importlib
import json
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jarvin.nucleo.contexto import Contexto
from jarvin.nucleo.modelos import agora


@dataclass
class Leitura:
    conector: str
    sensor: str
    intervalo_minutos: int
    argumentos: dict[str, Any]


def carregar_configuracao(caminho: Path) -> list[Leitura]:
    dados = tomllib.loads(Path(caminho).read_text(encoding="utf-8"))
    return [
        Leitura(l["conector"], l["sensor"], int(l.get("intervalo_minutos", 60)), l.get("argumentos", {}))
        for l in dados.get("leitura", [])
    ]


def _modulo_do_conector(nome: str) -> str:
    from jarvin.registro import MODULOS
    return MODULOS.get(nome, f"jarvin.{nome}.servidor")


class Vigia:
    def __init__(self, leituras: list[Leitura], contexto: Contexto):
        self.leituras = leituras
        self.contexto = contexto
        self.estado_arquivo = contexto.dados / "vigia_estado.json"
        self.eventos_arquivo = contexto.dados / "eventos.jsonl"
        self.estado: dict[str, dict[str, Any]] = (
            json.loads(self.estado_arquivo.read_text(encoding="utf-8")) if self.estado_arquivo.exists() else {}
        )

    def _salvar_estado(self) -> None:
        self.estado_arquivo.write_text(json.dumps(self.estado, indent=2, ensure_ascii=False), encoding="utf-8")

    async def ler(self, leitura: Leitura) -> dict[str, Any] | None:
        modulo = importlib.import_module(_modulo_do_conector(leitura.conector))
        servidor = modulo.conector
        servidor._contexto = self.contexto
        resultado = await servidor.sensores[leitura.sensor](**leitura.argumentos)
        chave = f"{leitura.conector}.{leitura.sensor}:{json.dumps(leitura.argumentos, sort_keys=True)}"
        assinatura = hashlib.sha256(json.dumps(resultado, sort_keys=True, default=str).encode()).hexdigest()
        anterior = self.estado.get(chave, {}).get("hash")
        self.estado[chave] = {"hash": assinatura, "lido_em": agora().isoformat()}
        self._salvar_estado()
        if anterior is None or anterior == assinatura:
            return None  # primeira leitura serve de linha de base
        evento = {"momento": agora().isoformat(), "chave": chave, "resultado": resultado}
        with self.eventos_arquivo.open("a", encoding="utf-8") as f:
            f.write(json.dumps(evento, ensure_ascii=False, default=str) + "\n")
        return evento

    async def ciclo(self, agora_s: float, ultima: dict[str, float]) -> list[dict[str, Any]]:
        eventos = []
        for leitura in self.leituras:
            chave = f"{leitura.conector}.{leitura.sensor}"
            if agora_s - ultima.get(chave, 0) >= leitura.intervalo_minutos * 60:
                ultima[chave] = agora_s
                if evento := await self.ler(leitura):
                    eventos.append(evento)
        return eventos

    def rodar(self, uma_vez: bool = False) -> None:
        ultima: dict[str, float] = {}
        while True:
            eventos = asyncio.run(self.ciclo(time.time(), ultima))
            for e in eventos:
                print(f"[vigia] mudanca em {e['chave']}")  # notificacao: placeholder
            if uma_vez:
                return
            time.sleep(30)
