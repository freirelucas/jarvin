"""Regras da troca de ocorrencia na ficha de frequencia do SouGov, segundo um padrao.

Logica pura, sem navegador, para ser testada isoladamente.

O padrao e informado pela pessoa (nada vem fixo no codigo):
  dias_semana   dias em que a troca se aplica, ex.: "seg,ter"
  codigo_de     ocorrencia a inativar
  codigo_para   ocorrencia a informar
  texto         motivo da inativacao e justificativa da nova ocorrencia
Dias com feriado (F), ponto facultativo (PF) ou qualquer outra ocorrencia ativa sao pulados.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from dataclasses import dataclass, field
from datetime import date, timedelta

DIAS_SEMANA = {"seg": 0, "ter": 1, "qua": 2, "qui": 3, "sex": 4, "sab": 5, "dom": 6}
NOMES_DIA = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho",
         "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"]



@dataclass
class DiaFicha:
    """Um dia lido da ficha de frequencia."""

    data: date
    rotulo: str = ""  # texto da linha do dia, ex.: "Dia 07 - segunda-feira (F)"
    ocorrencias_ativas: list[str] = field(default_factory=list)  # codigos das ocorrencias ativas

    @property
    def feriado_ou_facultativo(self) -> bool:
        return bool(re.search(r"\((F|PF)\)", self.rotulo))


@dataclass
class Decisao:
    data: date
    tratar: bool
    motivo: str

    def como_dict(self) -> dict:
        return {"data": self.data.isoformat(), "dia_semana": NOMES_DIA[self.data.weekday()],
                "tratar": self.tratar, "motivo": self.motivo}


def ler_dias_semana(texto: str) -> set[int]:
    """'qua,qui' -> {2, 3}."""
    dias = set()
    for parte in texto.split(","):
        parte = parte.strip().lower()[:3]
        if parte not in DIAS_SEMANA:
            raise ValueError(f"dia da semana desconhecido: {parte!r}; use seg, ter, qua, qui, sex")
        dias.add(DIAS_SEMANA[parte])
    return dias


def ler_datas(texto: str) -> list[date]:
    """'2026-11-04, 2026-11-05' -> [date, date]. Vazio -> []."""
    return [date.fromisoformat(p.strip()) for p in texto.split(",") if p.strip()]


def rotulo_mes(mes: int, ano: int) -> str:
    """Texto da opcao no seletor de mes do SouGov, ex.: 'Novembro de 2026'."""
    return f"{MESES[mes - 1]} de {ano}"


def mes_anterior(hoje: date) -> tuple[int, int]:
    primeiro = hoje.replace(day=1)
    ultimo_mes = primeiro - timedelta(days=1)
    return ultimo_mes.month, ultimo_mes.year


def decidir(dia: DiaFicha, dias_semana: set[int], codigo_de: str, codigo_para: str,
            datas_a_pular: set[date]) -> Decisao:
    if dia.data.weekday() not in dias_semana:
        return Decisao(dia.data, False, "fora dos dias do padrão")
    if dia.data in datas_a_pular:
        return Decisao(dia.data, False, "data excluída pela pessoa")
    if dia.feriado_ou_facultativo:
        return Decisao(dia.data, False, "feriado ou ponto facultativo")
    ativas = sorted(set(dia.ocorrencias_ativas))
    if ativas == [codigo_para]:
        return Decisao(dia.data, False, f"já está com {codigo_para}")
    if ativas == [codigo_de]:
        return Decisao(dia.data, True, f"trocar {codigo_de} por {codigo_para}")
    if not ativas:
        return Decisao(dia.data, False, "sem ocorrência ativa; conferir na tela")
    return Decisao(dia.data, False, f"outra ocorrência ativa ({', '.join(ativas)}), ex.: férias ou licença")


def planejar(dias: list[DiaFicha], dias_semana: set[int], codigo_de: str,
             codigo_para: str, datas_a_pular: set[date] | None = None) -> list[Decisao]:
    datas_a_pular = datas_a_pular or set()
    return [
        d for d in (decidir(dia, dias_semana, codigo_de, codigo_para, datas_a_pular) for dia in dias)
        if d.motivo != "fora dos dias do padrão"
    ]


CAMPOS_PADRAO = ("dias_semana", "codigo_de", "codigo_para", "texto")


class PadraoAusente(ValueError):
    pass


def arquivo_padrao(dados: Path) -> Path:
    return Path(dados) / "padrao_frequencia.toml"


def resolver_padrao(dados: Path, **informado: str) -> dict[str, str]:
    """Junta o padrao salvo em $JARVIN_DADOS/padrao_frequencia.toml com o informado na chamada (que prevalece)."""
    salvo: dict[str, str] = {}
    arq = arquivo_padrao(dados)
    if arq.exists():
        salvo = {k: str(v) for k, v in tomllib.loads(arq.read_text(encoding="utf-8")).items()}
    padrao = {c: (informado.get(c) or salvo.get(c, "")).strip() for c in CAMPOS_PADRAO}
    faltam = [c for c, v in padrao.items() if not v]
    if faltam:
        raise PadraoAusente(
            f"Padrão de frequência incompleto: falta {', '.join(faltam)}. Informe na chamada ou grave em {arq} "
            "(modelo em padrao_frequencia.exemplo.toml)."
        )
    ler_dias_semana(padrao["dias_semana"])  # valida
    return padrao
