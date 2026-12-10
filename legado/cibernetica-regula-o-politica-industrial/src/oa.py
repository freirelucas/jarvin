"""Acesso ao OpenAlex: pool polido (mailto) + chave Premium via ambiente + cache em disco.

Lê do ambiente (ex.: secret do GitHub):
  OPENALEX_MAILTO   e-mail do pool polido (grátis; padrão SEU_EMAIL_AQUI)
  OPENALEX_API_KEY  chave do OpenAlex Premium (opcional) — sobe os limites de taxa
  OA_CACHE          diretório do cache de consultas (padrão data/oa_cache)

Sem a chave, usa o pool polido grátis (10 req/s, 100k/dia). `get()` tem backoff
exponencial que honra o 429 E **guarda cada resposta em disco** (por URL): re-execução
e depuração não re-consultam o OpenAlex e sobrevivem a quebras no meio do funil.
"""
import gzip
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import budget  # noqa: E402  (PR-4 — contabiliza custo dos fetches e aplica o teto diário)

MAILTO = os.environ.get("OPENALEX_MAILTO", os.environ.get("OPENALEX_EMAIL", ""))
API_KEY = os.environ.get("OPENALEX_API_KEY", "")
if not API_KEY:
    # fallback: ~/.openalex_key (fora do repo; não commitado). Permite persistir
    # entre subshells em sessões Claude Code sem mexer no .bashrc do snapshot.
    _key_file = os.path.expanduser("~/.openalex_key")
    if os.path.exists(_key_file):
        try:
            API_KEY = open(_key_file).read().strip()
        except Exception:
            pass
UA = {"User-Agent": f"scisci-ipea/1.0 (mailto:{MAILTO})"}
CACHE = os.environ.get("OA_CACHE", os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "oa_cache"))


def _augment(url):
    sep = "&" if "?" in url else "?"
    extra = "mailto=" + urllib.parse.quote(MAILTO)
    if API_KEY:
        extra += "&api_key=" + urllib.parse.quote(API_KEY)
    return url + sep + extra


def _cache_file(url):
    h = hashlib.sha1(url.encode("utf-8")).hexdigest()
    return os.path.join(CACHE, h[:2], h + ".json.gz")


def _read_cache(cf):
    """Lê o cache gzip; aceita o formato legado .json (sem .gz) por segurança."""
    if os.path.exists(cf):
        try:
            with gzip.open(cf, "rt", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    legacy = cf[:-3]  # .json sem o .gz
    if os.path.exists(legacy):
        try:
            return json.load(open(legacy, encoding="utf-8"))
        except Exception:
            pass
    return None


def get(url, use_cache=True):
    """GET JSON com pool polido/chave, **cache gzip em disco** e backoff honrando o 429.

    O cache é por URL (independe da credencial) e comprimido (~5–10× menor, imutável:
    cada consulta é gravada uma vez). Só respostas bem-sucedidas entram — um 429
    esgotado devolve {} e NÃO envenena o cache."""
    cf = _cache_file(url)
    if use_cache:
        cached = _read_cache(cf)
        if cached is not None:
            return cached
    # PR-3 — modo offline (OA_OFFLINE): cache-only. No miss devolve {} na hora, sem
    # tocar a rede e sem dormir nos retries. É o primitivo que torna a regeneração
    # de derivados a partir do cache versionado reprodutível e RÁPIDA (sem ele, um
    # miss offline gastaria 7 retries × backoff). run_all --offline (PR-5) e o
    # guarda-corpo de budget (PR-4) reutilizam esta porta.
    if os.environ.get("OA_OFFLINE", "").strip().lower() not in ("", "0", "false", "no"):
        return {}
    # PR-4 — guarda-corpo de budget: se o gasto do dia já alcançou o teto diário
    # (OA_DAILY_CAP_USD, padrão US$1.00), para de buscar não-cacheados e devolve {}.
    if budget.over_cap():
        sys.stderr.write(f"[oa] teto diário de budget atingido (US${budget.daily_cap():.2f}); "
                         f"devolvendo {{}} sem buscar não-cacheado.\n")
        return {}
    u = _augment(url)
    for i in range(7):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=45) as r:
                data = json.load(r)
            if use_cache:
                # gravação atômica: escreve em .tmp e renomeia — evita .gz truncado
                # se o processo morrer no meio (e portanto evita lixo comitado pelo hook).
                os.makedirs(os.path.dirname(cf), exist_ok=True)
                tmp = cf + ".tmp"
                with gzip.open(tmp, "wt", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False)
                os.replace(tmp, cf)
            budget.add_cost(url, data)   # PR-4 — conta o custo deste fetch não-cacheado
            return data
        except urllib.error.HTTPError as e:
            time.sleep(min(60, 5 * (2 ** i)) if e.code == 429 else 3)
        except Exception:
            time.sleep(3)
    return {}

