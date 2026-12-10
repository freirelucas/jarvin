"""Subcomponente de pesquisa como servidor MCP.

Implementado: literatura no OpenAlex; busca no corpus local (SQLite FTS5).
Esboco: Crossref, SciELO. Dados publicos (Ipeadata, SIDRA, SIORG etc.) ficam em riobaldo/dados_publicos.
A pesquisa na web usa a ferramenta webfetch do proprio OpenCode, com as regras
do agente .opencode/agents/pesquisa.md (nunca enviar texto de documento interno).
"""

from __future__ import annotations

from jarvin.nucleo.conector import ServidorConector

from . import corpus, openalex

conector = ServidorConector("riobaldo-literatura")


@conector.sensor
def literatura_openalex(consulta: str, ano_minimo: int = 0, limite: int = 10) -> dict:
    """Busca obras no OpenAlex. Devolve titulo, autores, ano, fonte, DOI, citacoes, link de acesso aberto e resumo."""
    obras = openalex.buscar(consulta, ano_minimo=ano_minimo, limite=limite)
    return {"fonte": "OpenAlex", "consulta": consulta, "total_devolvido": len(obras), "obras": obras}


@conector.sensor
def radar_tema(consulta: str, agrupar_por: str = "ano", ano_minimo: int = 0, limite: int = 25) -> dict:
    """Radar de um tema no OpenAlex: número de obras agrupado por ano, periodico, topico, pais ou instituicao. Base da linha do tempo e do mapa de calor."""
    grupos = openalex.agrupar(consulta, agrupar_por, ano_minimo=ano_minimo)
    if agrupar_por == "ano":
        grupos = sorted(grupos, key=lambda g: str(g["chave"]))
    else:
        grupos = grupos[:limite]
    total = sum(g["obras"] for g in grupos)
    return {"fonte": "OpenAlex (group_by)", "consulta": consulta, "agrupado_por": agrupar_por,
            "total_devolvido": len(grupos), "obras_nos_grupos_devolvidos": total, "grupos": grupos,
            "aviso": "Contagens descritivas. Afirmar tendência ou tema emergente exige teste contra nulo (docs/09)."}


@conector.sensor
def corpus_local(consulta: str, limite: int = 10) -> dict:
    """Busca no indice local de documentos (BM25). Indexar antes com: jarvin corpus indexar <pasta>."""
    indice = conector.contexto.dados / "corpus.sqlite"
    achados = corpus.buscar(consulta, indice, limite)
    return {"fonte": "corpus local", "indice": str(indice), "total_devolvido": len(achados), "achados": achados}


if __name__ == "__main__":
    conector.rodar()
