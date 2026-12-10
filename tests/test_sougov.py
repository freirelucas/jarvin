import asyncio
import json
from datetime import date

import pytest

from jarvin.urutu_branco.sougov import regras, servidor

PADRAO = dict(dias_semana="seg,ter", codigo_de="9001", codigo_para="9002", texto="Padrão de teste")
from jarvin.urutu_branco.sougov.navegador import ErroFicha, _conferir_seletor
from jarvin.nucleo.contexto import Contexto


def _json(resposta):
    conteudos = resposta[0] if isinstance(resposta, tuple) else resposta
    return json.loads(conteudos[0].text)


class FichaFalsa:
    """Ficha fictícia de novembro de 2026. Dias 02 e 03/11 já estão com 9002."""

    def __init__(self):
        rot = lambda d, extra="": f"Dia {d:02d} - {regras.NOMES_DIA[date(2026, 11, d).weekday()]}{extra}"
        self.dias = {}
        for d in range(1, 31):
            data = date(2026, 11, d)
            ativas = [] if data.weekday() >= 5 else ["9001"]
            self.dias[data] = regras.DiaFicha(data, rot(d), ativas)
        self.dias[date(2026, 11, 2)].ocorrencias_ativas = ["9002"]
        self.dias[date(2026, 11, 3)].ocorrencias_ativas = ["9002"]
        self.dias[date(2026, 11, 17)].rotulo += " (PF)"
        self.dias[date(2026, 11, 24)].ocorrencias_ativas = ["0016"]  # ex.: férias
        self.chamadas = []

    async def ler_mes(self, mes, ano):
        return [regras.DiaFicha(d.data, d.rotulo, list(d.ocorrencias_ativas)) for d in self.dias.values()]

    async def inativar(self, dia, codigo, motivo):
        self.chamadas.append(("inativar", dia, codigo, motivo))
        self.dias[dia].ocorrencias_ativas.remove(codigo)
        return "ok"

    async def informar(self, dia, codigo, justificativa):
        self.chamadas.append(("informar", dia, codigo, justificativa))
        self.dias[dia].ocorrencias_ativas.append(codigo)
        return "ok"

    async def fechar(self):
        pass


@pytest.fixture
def ficha(tmp_path):
    falsa = FichaFalsa()

    async def abrir():
        return falsa

    servidor.abrir_ficha = abrir
    servidor.conector._contexto = Contexto(dados=tmp_path, simulacao=False)
    return falsa


def chamar(nome, **kw):
    return _json(asyncio.run(servidor.conector.mcp.call_tool(nome, kw)))


def test_plano(ficha):
    r = chamar("sensor_plano_frequencia", mes=11, ano=2026, **PADRAO)
    assert r["datas_a_tratar"] == "2026-11-09,2026-11-10,2026-11-16,2026-11-23,2026-11-30"
    motivos = {d["data"]: d["motivo"] for d in r["decisoes"] if not d["tratar"]}
    assert motivos["2026-11-02"].startswith("já está")
    assert motivos["2026-11-17"] == "feriado ou ponto facultativo"
    assert "outra ocorrência" in motivos["2026-11-24"]


def test_sem_padrao_pede_padrao(ficha):
    r = chamar("sensor_plano_frequencia", mes=11, ano=2026)
    assert r["erro"] == "padrao_ausente" and ficha.chamadas == []


def test_padrao_salvo_em_arquivo(ficha):
    arq = regras.arquivo_padrao(servidor.conector.contexto.dados)
    arq.write_text("\n".join(f'{k} = "{v}"' for k, v in PADRAO.items()), encoding="utf-8")
    r = chamar("sensor_plano_frequencia", mes=11, ano=2026)
    assert r["total_a_tratar"] == 5


def test_efetor_exige_aprovacao_reconfere_e_avisa(ficha):
    p = chamar("efetor_propor_aplicar_padrao_frequencia", mes=11, ano=2026,
               datas="2026-11-09,2026-11-10,2026-11-17", justificativa="lançamentos do mês", **PADRAO)
    r = chamar("efetor_executar", minuta_id=p["minuta_id"])
    assert r["erro"] == "nao_aprovada" and ficha.chamadas == []

    servidor.conector.contexto.minutas.aprovar(p["minuta_id"], por="pessoa")
    r = chamar("efetor_executar", minuta_id=p["minuta_id"])
    res = r["resultado"]
    assert [i["feito"] for i in res["itens"]] == [True, True, False]  # 17/11 é ponto facultativo
    assert all(i["conferido"] for i in res["itens"] if i["feito"])
    assert "assine" in res["aviso"]
    assert ficha.chamadas[0] == ("inativar", date(2026, 11, 9), "9001", "Padrão de teste")
    assert ficha.chamadas[1] == ("informar", date(2026, 11, 9), "9002", "Padrão de teste")


def test_data_de_outro_mes_recusada(ficha):
    p = chamar("efetor_propor_aplicar_padrao_frequencia", mes=11, ano=2026, datas="2026-12-01",
               justificativa="x", **PADRAO)
    servidor.conector.contexto.minutas.aprovar(p["minuta_id"], por="pessoa")
    r = chamar("efetor_executar", minuta_id=p["minuta_id"])
    assert r["erro"] == "ValueError" and ficha.chamadas == []


def test_excluir_proibido():
    with pytest.raises(ErroFicha):
        _conferir_seletor("#btnExcluir")


def test_regras_auxiliares():
    assert regras.mes_anterior(date(2026, 12, 1)) == (11, 2026)
    assert regras.mes_anterior(date(2027, 1, 4)) == (12, 2026)
    assert regras.rotulo_mes(3, 2027) == "Março de 2027"
    assert regras.ler_dias_semana("qua, qui") == {2, 3}
    d = regras.DiaFicha(date(2026, 11, 9), "Dia 09 - segunda-feira", ["9001", "0016"])
    assert "outra ocorrência" in regras.decidir(d, {0}, "9001", "9002", set()).motivo
