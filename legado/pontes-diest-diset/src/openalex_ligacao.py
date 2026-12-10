"""Ligação das obras do Repositório ao OpenAlex, pelos DOIs do próprio corpus.

Entrada: data/repo_items.jsonl.gz (DOI extraído do texto de 'citation', limpo).
Consulta: api.openalex.org/works, filtro doi:<lote de 50>, campos válidos do select.
Chave: variável OPENALEX_API_KEY (declarada na célula; nunca gravada no resultado).

Saídas:
  data/openalex_obras_ipea.json    obras casadas, ligação uuid -> ID, procedência e falhas
  data/cache_openalex_ligacao/     resposta crua de cada lote (reprocessável sem rede)

Uso:  OPENALEX_API_KEY=... python src/openalex_ligacao.py
"""
import gzip
import json
import os
import re
import time
import datetime
import urllib.error
import urllib.parse
import urllib.request
import collections

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(RAIZ, "data")
ITENS = os.path.join(DATA, "repo_items.jsonl.gz")
SAIDA = os.path.join(DATA, "openalex_obras_ipea.json")
CACHE = os.path.join(DATA, "cache_openalex_ligacao")
LOTE = 50
PAUSA = 0.3
TENTATIVAS = 5
SELECT = ("id,doi,title,publication_year,type,primary_topic,topics,referenced_works,"
          "authorships,keywords,cited_by_count,open_access")
RE_DOI_TEXTO = re.compile(r"\b(10\.\d{4,9}/[^\s,;)\]\"<]+)")
RE_DOI_OK = re.compile(r"^10\.\d{4,9}/\S{4,}$")


def limpa_doi(d):
    return re.sub(r"[\'\"\.,;:)\]]+$", "", d).lower()


def dois_do_corpus():
    """uuid -> DOI limpo, a partir do texto de citation/desc_other/abstract/uri/title."""
    mapa = {}
    with gzip.open(ITENS, "rt", encoding="utf-8") as f:
        for ln in f:
            it = json.loads(ln)
            txt = " ".join(str(it.get(k) or "") for k in ("citation", "desc_other", "abstract", "uri", "title"))
            m = RE_DOI_TEXTO.search(txt)
            if not m:
                continue
            d = limpa_doi(m.group(1))
            if RE_DOI_OK.match(d):
                mapa[it["uuid"]] = d
    return mapa


def consulta_lote(i, dois, chave):
    os.makedirs(CACHE, exist_ok=True)
    arq = os.path.join(CACHE, f"lote_{i:04d}.json")
    if os.path.exists(arq):
        with open(arq, encoding="utf-8") as f:
            return json.load(f), "cache"
    filtro = "doi:" + "|".join(dois)
    url = ("https://api.openalex.org/works?filter=" + urllib.parse.quote(filtro, safe=":|/")
           + f"&per-page={LOTE}&select=" + SELECT + "&api_key=" + urllib.parse.quote(chave))
    ultimo = None
    for t in range(TENTATIVAS):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "science-agent"})
            with urllib.request.urlopen(req, timeout=120) as r:
                dados = json.load(r)
            with open(arq, "w", encoding="utf-8", newline="") as f:
                json.dump(dados, f, ensure_ascii=False)
            return dados, "rede"
        except urllib.error.HTTPError as e:
            ultimo = f"HTTP {e.code}"
            if e.code not in (429, 500, 502, 503, 504):
                break
        except (urllib.error.URLError, TimeoutError) as e:
            ultimo = type(e).__name__
        time.sleep(2 ** t)
    return None, ultimo


def main():
    chave = os.environ.get("OPENALEX_API_KEY")
    if not chave:
        raise SystemExit("OPENALEX_API_KEY ausente: declare a credencial OpenAlex na célula")
    uuid_doi = dois_do_corpus()
    doi_uuids = collections.defaultdict(list)
    for u, d in uuid_doi.items():
        doi_uuids[d].append(u)
    dois = sorted(doi_uuids)
    lotes = [dois[i:i + LOTE] for i in range(0, len(dois), LOTE)]
    obras, falhas, origens = {}, [], collections.Counter()
    for i, lote in enumerate(lotes):
        dados, origem = consulta_lote(i, lote, chave)
        if dados is None:
            falhas.append({"lote": i, "dois": len(lote), "motivo": origem})
            continue
        origens[origem] += 1
        for rec in dados.get("results", []):
            d = (rec.get("doi") or "").lower().replace("https://doi.org/", "")
            obras[d] = rec
        if origem == "rede":
            time.sleep(PAUSA)
    ligacao = []
    sem = []
    for d, us in doi_uuids.items():
        rec = obras.get(d)
        if rec is None:
            sem.extend(us)
            continue
        for u in us:
            ligacao.append({"uuid": u, "doi": d, "openalex": rec.get("id")})
    resultado = {
        "_procedencia": {
            "fonte": "api.openalex.org/works",
            "filtro": "doi:<lote de 50 DOIs limpos>",
            "select": SELECT,
            "data_da_colheita": datetime.date.today().isoformat(),
            "entrada": "data/repo_items.jsonl.gz",
            "dois_distintos": len(dois),
            "lotes": len(lotes),
            "lotes_do_cache": origens["cache"],
            "lotes_da_rede": origens["rede"],
        },
        "_metricas": {
            "dois_casados": len(obras),
            "uuids_com_ligacao": len(ligacao),
            "uuids_sem_casamento": len(sem),
            "lotes_falhos": len(falhas),
        },
        "ligacao": ligacao,
        "sem_casamento": sem,
        "lotes_falhos": falhas,
        "obras": obras,
    }
    with open(SAIDA, "w", encoding="utf-8", newline="") as f:
        json.dump(resultado, f, ensure_ascii=False)
    print(json.dumps({"_metricas": resultado["_metricas"],
                      "_procedencia": resultado["_procedencia"]}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
