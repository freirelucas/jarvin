"""Sondagem da fase 0: o SEI do Ipea expoe a API REST do mod-wssei?

Nao envia credenciais. Faz GET em caminhos candidatos e informa o codigo HTTP.
Os caminhos sao hipoteses a confirmar na documentacao do modulo
(softwarepublico.gov.br/gitlab/sei/mod-wssei) e no codigo de referencia
mcp-seipro (github.com/sei-pro/mcp-seipro).
"""

from __future__ import annotations

import httpx

CAMINHOS_CANDIDATOS = [
    "/sei/modulos/wssei/controlador_ws.php/api/v2/versao",
    "/sei/modulos/wssei/controlador_ws.php/api/v1/versao",
    "/sei/modulos/wssei/controlador_ws.php/api/v2",
    "/sei/modulos/wssei/controlador_ws.php/api/v1",
]


def sondar(url_base: str, transporte: httpx.BaseTransport | None = None, verificar_tls: bool = True) -> list[dict]:
    resultados = []
    with httpx.Client(base_url=url_base.rstrip("/"), timeout=15, transport=transporte,
                      verify=verificar_tls, follow_redirects=False) as cliente:
        for caminho in CAMINHOS_CANDIDATOS:
            try:
                r = cliente.get(caminho)
                resultados.append({
                    "caminho": caminho,
                    "status": r.status_code,
                    "tipo_conteudo": r.headers.get("content-type", ""),
                    "inicio_corpo": r.text[:200],
                })
            except httpx.HTTPError as erro:
                resultados.append({"caminho": caminho, "status": None, "erro": f"{type(erro).__name__}: {erro}"})
    return resultados


def interpretar(resultados: list[dict]) -> str:
    """Leitura conservadora: JSON com status 200 ou 401 sugere modulo ativo."""
    for r in resultados:
        if r.get("status") in (200, 401) and "json" in r.get("tipo_conteudo", ""):
            return f"Provavel mod-wssei ativo em {r['caminho']} (HTTP {r['status']}). Confirmar com a TI."
    return "Nenhum caminho candidato respondeu como API JSON. Verificar com a TI ou seguir pela leitura web."
