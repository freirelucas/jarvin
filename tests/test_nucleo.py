import asyncio
import importlib
import json

import httpx
import pytest

from jarvin.nucleo.conector import ServidorConector
from jarvin.nucleo.contexto import Contexto
from jarvin.nucleo.minutas import TransicaoInvalida

from jarvin.registro import MODULOS as _REGISTRO

MODULOS = list(_REGISTRO.values())


@pytest.fixture
def ctx(tmp_path):
    return Contexto(dados=tmp_path, simulacao=True)


def _json(resposta):
    """call_tool devolve lista de conteudos ou (conteudos, estruturado), conforme a versao do SDK."""
    conteudos = resposta[0] if isinstance(resposta, tuple) else resposta
    return json.loads(conteudos[0].text)


def _ferramentas(servidor: ServidorConector):
    return asyncio.run(servidor.mcp.list_tools())


@pytest.mark.parametrize("modulo", MODULOS)
def test_nomes_e_esquemas_planos(modulo):
    """Toda ferramenta comeca com sensor_/efetor_ e nao usa $ref/$defs (exigencia do DeepSeek no OpenCode)."""
    servidor = importlib.import_module(modulo).conector
    for f in _ferramentas(servidor):
        assert f.name.startswith(("sensor_", "efetor_")), f.name
        esquema = json.dumps(f.inputSchema)
        assert "$ref" not in esquema and "$defs" not in esquema, f.name
        assert f.description, f"{f.name} sem descricao"


def test_parametro_complexo_recusado():
    s = ServidorConector("teste")
    with pytest.raises(TypeError):
        @s.sensor
        def ruim(filtro: dict) -> dict:
            "x"
            return {}


def test_ciclo_da_minuta(ctx):
    s = ServidorConector("teste", ctx)
    chamadas = []

    @s.efetor
    def escrever(alvo: str, texto: str) -> dict:
        "Escreve texto no alvo."
        chamadas.append((alvo, texto))
        return {"ok": True}

    async def chamar(nome, **kw):
        return _json(await s.mcp.call_tool(nome, kw))

    r = asyncio.run(chamar("efetor_propor_escrever", alvo="p1", texto="ola", justificativa="teste"))
    mid = r["minuta_id"]

    # sem aprovacao: recusa
    r = asyncio.run(chamar("efetor_executar", minuta_id=mid))
    assert r["erro"] == "nao_aprovada"

    ctx.minutas.aprovar(mid, por="pessoa")
    with pytest.raises(TransicaoInvalida):
        ctx.minutas.aprovar(mid, por="pessoa")

    # simulacao: nao chama o executor
    r = asyncio.run(chamar("efetor_executar", minuta_id=mid))
    assert r["estado"] == "simulada" and chamadas == []

    # execucao real com outra minuta
    ctx.simulacao = False
    mid2 = asyncio.run(chamar("efetor_propor_escrever", alvo="p2", texto="x", justificativa="t"))["minuta_id"]
    ctx.minutas.aprovar(mid2, por="pessoa")
    r = asyncio.run(chamar("efetor_executar", minuta_id=mid2))
    assert r["estado"] == "executada" and chamadas == [("p2", "x")]

    # minuta executada nao executa de novo
    r = asyncio.run(chamar("efetor_executar", minuta_id=mid2))
    assert r["erro"] == "nao_aprovada"

    ok, _ = ctx.auditoria.verificar()
    assert ok


def test_auditoria_detecta_adulteracao(ctx):
    for i in range(3):
        ctx.auditoria.registrar("a", "acao", f"alvo{i}")
    linhas = ctx.auditoria.caminho.read_text().splitlines()
    adulterada = json.loads(linhas[1])
    adulterada["alvo"] = "outro"
    linhas[1] = json.dumps(adulterada)
    ctx.auditoria.caminho.write_text("\n".join(linhas) + "\n")
    assert ctx.auditoria.verificar() == (False, 2)


def test_placeholder_responde_nao_implementado(ctx):
    from jarvin.urutu_branco.sisbolsas.servidor import conector
    conector._contexto = ctx
    r = _json(asyncio.run(conector.mcp.call_tool("sensor_placeholder_sensor", {"consulta": "x"})))
    assert r["erro"] == "nao_implementado"


def test_openalex_normaliza():
    from jarvin.riobaldo.literatura import openalex

    resposta = {"results": [{
        "id": "https://openalex.org/W1", "doi": "https://doi.org/10.1/x", "display_name": "Titulo",
        "publication_year": 2025, "cited_by_count": 3,
        "authorships": [{"author": {"display_name": "Fulana"}}],
        "primary_location": {"source": {"display_name": "Revista"}},
        "abstract_inverted_index": {"mundo": [1], "ola": [0]},
        "open_access": {"oa_url": "https://a.b/c.pdf"},
    }]}

    def responder(req: httpx.Request) -> httpx.Response:
        assert req.url.params["search"] == "cibernetica"
        assert req.url.params["filter"] == "from_publication_date:2020-01-01"
        return httpx.Response(200, json=resposta)

    obras = openalex.buscar("cibernetica", ano_minimo=2020, transporte=httpx.MockTransport(responder))
    assert obras[0]["resumo"] == "ola mundo"
    assert obras[0]["autores"] == ["Fulana"] and obras[0]["fonte"] == "Revista"


def test_corpus_local(tmp_path):
    from jarvin.riobaldo.literatura import corpus
    pasta = tmp_path / "docs"
    pasta.mkdir()
    (pasta / "a.md").write_text("Plano de transformação digital do ministério", encoding="utf-8")
    (pasta / "b.txt").write_text("Relatório de bolsas", encoding="utf-8")
    indice = tmp_path / "c.sqlite"
    assert corpus.indexar(pasta, indice) == 2
    achados = corpus.buscar("transformacao", indice)  # sem acento tambem encontra
    assert len(achados) == 1 and achados[0]["titulo"] == "a"


def test_sondagem_sei():
    from jarvin.urutu_branco.sei import sondagem

    def responder(req):
        if req.url.path.endswith("/api/v2/versao"):
            return httpx.Response(401, json={"erro": "token"})
        return httpx.Response(404, text="nao")

    r = sondagem.sondar("https://sei.exemplo", transporte=httpx.MockTransport(responder))
    assert "Provavel mod-wssei ativo" in sondagem.interpretar(r)


def test_vigia_registra_mudanca(ctx):
    from jarvin.vigia.agendador import Leitura, Vigia
    s = ServidorConector("teste_vigia", ctx)
    valores = iter([{"n": 1}, {"n": 1}, {"n": 2}])

    @s.sensor
    def contador() -> dict:
        "conta"
        return next(valores)

    import sys
    import types
    mod = types.ModuleType("jarvin.teste_vigia.servidor")
    mod.conector = s
    sys.modules["jarvin.teste_vigia.servidor"] = mod

    v = Vigia([Leitura("teste_vigia", "contador", 0, {})], ctx)
    assert asyncio.run(v.ler(v.leituras[0])) is None      # linha de base
    assert asyncio.run(v.ler(v.leituras[0])) is None      # igual
    assert asyncio.run(v.ler(v.leituras[0])) is not None  # mudou


def test_radar_tema_agrupa():
    from jarvin.riobaldo.literatura import openalex

    def responder(req):
        assert req.url.params["group_by"] == "primary_location.source.id"
        return httpx.Response(200, json={"group_by": [
            {"key": "https://openalex.org/S1", "key_display_name": "Revista A", "count": 7}]})

    g = openalex.agrupar("vsm", "periodico", transporte=httpx.MockTransport(responder))
    assert g == [{"chave": "https://openalex.org/S1", "nome": "Revista A", "obras": 7}]
    with pytest.raises(ValueError):
        openalex.agrupar("vsm", "inexistente")
