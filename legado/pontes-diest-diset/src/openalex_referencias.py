"""Resolve as referências por ID do OpenAlex (metadados de cada obra citada).

Entrada: data/openalex_obras_ipea.json (campo obras[*].referenced_works).
Consulta: api.openalex.org/works, filtro openalex_id:<lote de 50 IDs>.
Chave: OPENALEX_API_KEY (declarada na célula; não gravada).

Saídas:
  data/openalex_referencias_ipea.json   metadados das obras citadas + arestas obra -> referência
  data/cache_openalex_referencias/      resposta crua de cada lote
Uso:  OPENALEX_API_KEY=... python src/openalex_referencias.py
"""
import datetime
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(RAIZ, "data")
ENTRADA = os.path.join(DATA, "openalex_obras_ipea.json")
SAIDA = os.path.join(DATA, "openalex_referencias_ipea.json")
CACHE = os.path.join(DATA, "cache_openalex_referencias")
LOTE = 50
PAUSA = 0.3
TENTATIVAS = 5
SELECT = "id,doi,title,publication_year,type,primary_topic,cited_by_count"


def consulta_lote(i, ids, chave):
    os.makedirs(CACHE, exist_ok=True)
    arq = os.path.join(CACHE, f"lote_{i:04d}.json")
    if os.path.exists(arq):
        with open(arq, encoding="utf-8") as f:
            return json.load(f), "cache"
    filtro = "openalex_id:" + "|".join(ids)
    url = ("https://api.openalex.org/works?filter=" + urllib.parse.quote(filtro, safe=":|/")
           + f"&per-page={LOTE}&select=" + SELECT + "&api_key=" + urllib.parse.quote(chave))
    motivo = None
    for t in range(TENTATIVAS):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "science-agent"})
            with urllib.request.urlopen(req, timeout=120) as r:
                dados = json.load(r)
            with open(arq, "w", encoding="utf-8", newline="") as f:
                json.dump(dados, f, ensure_ascii=False)
            return dados, "rede"
        except urllib.error.HTTPError as e:
            motivo = f"HTTP {e.code}"
            if e.code not in (429, 500, 502, 503, 504):
                break
        except (urllib.error.URLError, TimeoutError) as e:
            motivo = type(e).__name__
        time.sleep(2 ** t)
    return None, motivo


def main():
    chave = os.environ.get("OPENALEX_API_KEY")
    if not chave:
        raise SystemExit("OPENALEX_API_KEY ausente: declare a credencial OpenAlex na célula")
    base = json.load(open(ENTRADA, encoding="utf-8"))
    obras = base["obras"]
    ids = sorted({r for v in obras.values() for r in (v.get("referenced_works") or [])})
    lotes = [ids[i:i + LOTE] for i in range(0, len(ids), LOTE)]
    meta, falhas, origens = {}, [], {"cache": 0, "rede": 0}
    for i, lote in enumerate(lotes):
        dados, origem = consulta_lote(i, lote, chave)
        if dados is None:
            falhas.append({"lote": i, "ids": len(lote), "motivo": origem})
            continue
        origens[origem] += 1
        for rec in dados.get("results", []):
            meta[rec["id"]] = rec
        if origem == "rede":
            time.sleep(PAUSA)
    arestas = []
    for uuid_obra_oa, v in obras.items():
        for r in (v.get("referenced_works") or []):
            arestas.append({"obra_openalex": v.get("id"), "referencia_openalex": r,
                            "referencia_resolvida": r in meta})
    ids_nao = [r for r in ids if r not in meta]
    resultado = {
        "_procedencia": {
            "fonte": "api.openalex.org/works", "filtro": "openalex_id:<lote de 50 IDs>",
            "select": SELECT, "data_da_colheita": datetime.date.today().isoformat(),
            "entrada": "data/openalex_obras_ipea.json",
            "ids_distintos": len(ids), "lotes": len(lotes),
            "lotes_do_cache": origens["cache"], "lotes_da_rede": origens["rede"],
        },
        "_metricas": {
            "ids_distintos": len(ids), "ids_resolvidos": len(meta),
            "ids_nao_resolvidos": len(ids_nao), "arestas": len(arestas),
            "lotes_falhos": len(falhas),
        },
        "arestas": arestas,
        "referencias": meta,
        "nao_resolvidos": ids_nao,
        "lotes_falhos": falhas,
    }
    with open(SAIDA, "w", encoding="utf-8", newline="") as f:
        json.dump(resultado, f, ensure_ascii=False)
    print(json.dumps({"_metricas": resultado["_metricas"], "_procedencia": resultado["_procedencia"]},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
