"""Cliente minimo da API do OpenAlex (https://api.openalex.org). Implementacao de referencia.

Variaveis opcionais: OPENALEX_EMAIL (parametro mailto) e OPENALEX_CHAVE (parametro api_key).
"""

from __future__ import annotations

import os
from typing import Any

import httpx

URL = "https://api.openalex.org/works"


def reconstruir_resumo(indice_invertido: dict[str, list[int]] | None) -> str:
    if not indice_invertido:
        return ""
    posicoes: dict[int, str] = {}
    for palavra, lugares in indice_invertido.items():
        for p in lugares:
            posicoes[p] = palavra
    return " ".join(posicoes[i] for i in sorted(posicoes))


def normalizar(obra: dict[str, Any]) -> dict[str, Any]:
    local = obra.get("primary_location") or {}
    fonte = (local.get("source") or {}).get("display_name", "")
    autores = [
        (a.get("author") or {}).get("display_name", "")
        for a in obra.get("authorships", [])
    ]
    return {
        "openalex_id": obra.get("id", ""),
        "doi": obra.get("doi") or "",
        "titulo": obra.get("display_name") or obra.get("title") or "",
        "ano": obra.get("publication_year"),
        "autores": [a for a in autores if a],
        "fonte": fonte,
        "citacoes": obra.get("cited_by_count", 0),
        "acesso_aberto": (obra.get("open_access") or {}).get("oa_url") or "",
        "resumo": reconstruir_resumo(obra.get("abstract_inverted_index")),
    }


def buscar(consulta: str, ano_minimo: int = 0, limite: int = 10,
           transporte: httpx.BaseTransport | None = None) -> list[dict[str, Any]]:
    parametros: dict[str, Any] = {"search": consulta, "per-page": max(1, min(limite, 50))}
    if ano_minimo:
        parametros["filter"] = f"from_publication_date:{ano_minimo}-01-01"
    if email := os.environ.get("OPENALEX_EMAIL"):
        parametros["mailto"] = email
    if chave := os.environ.get("OPENALEX_CHAVE"):
        parametros["api_key"] = chave
    with httpx.Client(timeout=30, transport=transporte) as cliente:
        resposta = cliente.get(URL, params=parametros)
        resposta.raise_for_status()
        return [normalizar(o) for o in resposta.json().get("results", [])]


CAMPOS_AGRUPAMENTO = {
    "ano": "publication_year",
    "periodico": "primary_location.source.id",
    "topico": "primary_topic.id",
    "pais": "authorships.countries",
    "instituicao": "authorships.institutions.lineage",
}


def agrupar(consulta: str, campo: str, ano_minimo: int = 0,
            transporte: httpx.BaseTransport | None = None) -> list[dict[str, Any]]:
    """Contagem de obras por campo (group_by do OpenAlex). Devolve [{chave, nome, obras}]."""
    if campo not in CAMPOS_AGRUPAMENTO:
        raise ValueError(f"campo deve ser um de {sorted(CAMPOS_AGRUPAMENTO)}")
    parametros: dict[str, Any] = {"search": consulta, "group_by": CAMPOS_AGRUPAMENTO[campo]}
    if ano_minimo:
        parametros["filter"] = f"from_publication_date:{ano_minimo}-01-01"
    if email := os.environ.get("OPENALEX_EMAIL"):
        parametros["mailto"] = email
    if chave := os.environ.get("OPENALEX_CHAVE"):
        parametros["api_key"] = chave
    with httpx.Client(timeout=30, transport=transporte) as cliente:
        resposta = cliente.get(URL, params=parametros)
        resposta.raise_for_status()
        grupos = resposta.json().get("group_by", [])
    return [{"chave": g.get("key"), "nome": g.get("key_display_name"), "obras": g.get("count", 0)} for g in grupos]
