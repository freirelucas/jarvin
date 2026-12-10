"""Jarvin Urutu-Branco — SouGov, ficha de frequência: lançamentos segundo um padrão.

A pessoa informa o padrão uma vez (dias da semana, ocorrência de origem, ocorrência de
destino, texto), na chamada ou em $JARVIN_DADOS/padrao_frequencia.toml. O operador faz os
lançamentos e, ao final, avisa que a ficha está pronta para a pessoa conferir e assinar.

Sensores:
  sensor_ficha_frequencia(mes, ano)
  sensor_plano_frequencia(mes, ano, [padrão], datas_a_pular)
Efetor:
  efetor_propor_aplicar_padrao_frequencia(mes, ano, datas, [padrão], justificativa)

Login: `jarvin sougov entrar` (a pessoa entra pelo gov.br numa janela visível).
Fora do escopo: assinar ou homologar a ficha, botão Excluir, qualquer outro dado funcional.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date

from jarvin.nucleo.conector import ServidorConector

from . import regras
from .navegador import Ficha, FichaSouGov

conector = ServidorConector("urutu-sougov")

AVISO_ASSINATURA = ("Lançamentos concluídos. Confira a ficha no SouGov e assine (ou homologue) você mesmo: "
                    "o Jarvin não assina.")


async def _abrir_ficha_real() -> Ficha:
    return await FichaSouGov(conector.contexto.dados, visivel=True).abrir()


# Substituível em teste por uma ficha falsa.
abrir_ficha: Callable = _abrir_ficha_real


def _padrao(dias_semana: str, codigo_de: str, codigo_para: str, texto: str) -> dict[str, str]:
    return regras.resolver_padrao(conector.contexto.dados, dias_semana=dias_semana, codigo_de=codigo_de,
                                  codigo_para=codigo_para, texto=texto)


def _dias_como_dict(dias: list[regras.DiaFicha]) -> list[dict]:
    return [{"data": d.data.isoformat(), "rotulo": d.rotulo, "ocorrencias_ativas": d.ocorrencias_ativas}
            for d in dias]


@conector.sensor
async def ficha_frequencia(mes: int, ano: int) -> dict:
    """Lê a ficha de frequência do mês no SouGov: rótulo de cada dia e ocorrências ativas."""
    ficha = await abrir_ficha()
    try:
        dias = await ficha.ler_mes(mes, ano)
    finally:
        await ficha.fechar()
    return {"fonte": "SouGov, ficha de frequência", "referencia": regras.rotulo_mes(mes, ano),
            "total_devolvido": len(dias), "dias": _dias_como_dict(dias)}


@conector.sensor
async def plano_frequencia(mes: int, ano: int, dias_semana: str = "", codigo_de: str = "",
                           codigo_para: str = "", texto: str = "", datas_a_pular: str = "") -> dict:
    """Aplica o padrão de frequência ao mês e mostra quais datas trocar e quais pular, com o motivo. Campos vazios usam o padrão salvo. Não altera nada."""
    try:
        padrao = _padrao(dias_semana, codigo_de, codigo_para, texto)
    except regras.PadraoAusente as erro:
        return {"erro": "padrao_ausente", "mensagem": str(erro)}
    ficha = await abrir_ficha()
    try:
        dias = await ficha.ler_mes(mes, ano)
    finally:
        await ficha.fechar()
    decisoes = regras.planejar(dias, regras.ler_dias_semana(padrao["dias_semana"]), padrao["codigo_de"],
                               padrao["codigo_para"], set(regras.ler_datas(datas_a_pular)))
    tratar = [d.data.isoformat() for d in decisoes if d.tratar]
    return {
        "fonte": "SouGov, ficha de frequência", "referencia": regras.rotulo_mes(mes, ano), "padrao": padrao,
        "datas_a_tratar": ",".join(tratar), "total_a_tratar": len(tratar),
        "total_a_pular": sum(not d.tratar for d in decisoes),
        "decisoes": [d.como_dict() for d in decisoes],
        "proximo_passo": "Mostrar à pessoa; se concordar, propor efetor_propor_aplicar_padrao_frequencia com datas_a_tratar.",
    }


@conector.efetor
async def aplicar_padrao_frequencia(mes: int, ano: int, datas: str, dias_semana: str = "", codigo_de: str = "",
                                    codigo_para: str = "", texto: str = "") -> dict:
    """Na ficha do SouGov, para cada data: inativa a ocorrência de origem e informa a de destino, com o texto do padrão. Ao final, avisa para a pessoa conferir e assinar. Nunca exclui registro nem assina."""
    padrao = _padrao(dias_semana, codigo_de, codigo_para, texto)
    alvo = regras.ler_datas(datas)
    fora = [d.isoformat() for d in alvo if (d.month, d.year) != (mes, ano)]
    if fora:
        raise ValueError(f"datas fora de {regras.rotulo_mes(mes, ano)}: {', '.join(fora)}")

    de, para, txt = padrao["codigo_de"], padrao["codigo_para"], padrao["texto"]
    ficha = await abrir_ficha()
    relatorio: list[dict] = []
    try:
        # Reconfere a elegibilidade no momento da execução: a ficha pode ter mudado desde a aprovação.
        dias = await ficha.ler_mes(mes, ano)
        decisoes = {d.data: d for d in regras.planejar(dias, regras.ler_dias_semana(padrao["dias_semana"]), de, para)}
        for dia in alvo:
            decisao = decisoes.get(dia)
            if decisao is None or not decisao.tratar:
                relatorio.append({"data": dia.isoformat(), "feito": False,
                                  "motivo": decisao.motivo if decisao else "data não lida na ficha"})
                continue
            try:
                await ficha.inativar(dia, de, txt)
                await ficha.informar(dia, para, txt)
                relatorio.append({"data": dia.isoformat(), "feito": True})
            except Exception as erro:  # para na primeira falha: a pessoa confere antes de seguir
                relatorio.append({"data": dia.isoformat(), "feito": False, "erro": str(erro)})
                break

        depois = {d.data: d for d in await ficha.ler_mes(mes, ano)}
        for item in relatorio:
            if item["feito"]:
                ativas = sorted(set(depois[date.fromisoformat(item["data"])].ocorrencias_ativas))
                item["conferido"] = ativas == [para]
                item["ocorrencias_depois"] = ativas
    finally:
        await ficha.fechar()

    feitos = sum(i["feito"] for i in relatorio)
    conferidos = sum(i.get("conferido", False) for i in relatorio)
    return {"referencia": regras.rotulo_mes(mes, ano), "pedidas": len(alvo), "feitas": feitos,
            "conferidas": conferidos, "itens": relatorio,
            "aviso": AVISO_ASSINATURA if feitos and feitos == conferidos else
                     "Há datas não lançadas ou não conferidas: revise antes de assinar."}


if __name__ == "__main__":
    conector.rodar()
