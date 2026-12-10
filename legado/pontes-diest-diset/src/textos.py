"""Texto integral das obras: as 5 primeiras e as 5 últimas prosas, e as minibios dos autores.

O DSpace do Ipea guarda, para cada obra, um pacote TEXT com o texto já extraído do PDF
(`*.pdf.txt`). Este módulo:

  1. colhe    — para cada item de data/repo_items.jsonl.gz, acha o .txt principal e baixa o
                texto (inteiro até MAX_FULL bytes; acima disso, cabeça e cauda por Range).
                Cache cru em data/textos_cache/ (fora do git), retomável e paralelo.
  2. extrai   — remonta parágrafos, separa prosa de expediente, sumário, tabela e referência,
                guarda até 15 candidatas do início e 15 do fim, e as minibios da cabeça
                (nome, vínculo, diretoria, instituição, e-mail) — tudo como está na obra.
  3. seleciona — descarta parágrafos que se repetem em muitas obras (texto institucional) e
                fica com as 5 primeiras e as 5 últimas prosas de cada obra.

Saída: data/textos.jsonl.gz, uma linha por obra:
  {uuid, arquivo, tamanho, completo, n_prosas, primeiras[5], ultimas[5], minibios[...],
   referencias[{texto, primeiro_autor, ano, doi, interna}]}
e data/textos_resumo.json (cobertura por tipo e década, vínculos e diretorias achados).

Só stdlib. Uso:
  python src/textos.py                 # colhe o que falta e extrai (rede; ~horas a frio)
  python src/textos.py --so-extrair    # só refaz extração/seleção a partir do cache
  python src/textos.py --amostra 50    # colhe e extrai 50 obras, para teste
  TEXTOS_WORKERS=6 (padrão)  TEXTOS_PAUSA=0.3
"""
import argparse
import collections
import concurrent.futures as cf
import gzip
import io
import hashlib
import json
import os
import re
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import net  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
ITEMS = os.path.join(DATA, "repo_items.jsonl.gz")
CACHE = os.path.join(DATA, "textos_cache")
OUT = os.path.join(DATA, "textos.jsonl.gz")
RESUMO = os.path.join(DATA, "textos_resumo.json")
API = "https://repositorio.ipea.gov.br/server/api/core"
UA = "pontes-diest-diset/0.1 (pesquisa cienciometrica; contato via IPEA)"
WORKERS = int(os.environ.get("TEXTOS_WORKERS", "6"))
PAUSA = float(os.environ.get("TEXTOS_PAUSA", "0.3"))
MAX_FULL = 1_500_000           # acima disso, só cabeça e cauda
PARTE = 300_000                # bytes de cabeça e de cauda nos textos grandes
N_CAND = 15                    # candidatas guardadas de cada ponta antes de tirar o repetido
N_SEL = 5
REPETIDO = 15                  # parágrafo presente em >= REPETIDO obras = texto institucional


# ───────────────────────────── 1. colheita ─────────────────────────────

def _get(url, rng=None, tries=5):
    # Este módulo NÃO usa net.py de propósito: o cache dele é por item do repositório (não
    # por URL), guarda um registro já composto, fica fora do git, usa requisição parcial
    # (Range) nos textos grandes e colhe em paralelo. Nada disso o net.py faz. O que se
    # importa do net.py é o guarda de reprodução, que faltava aqui.
    if net.OFFLINE:
        raise RuntimeError(f"NET_OFFLINE=1 e sem cache para {url}")
    h = {"User-Agent": UA}
    if rng:
        h["Range"] = rng
    last = None
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=90) as r:
                raw = r.read()
            time.sleep(PAUSA)
            return raw
        except urllib.error.HTTPError as e:
            if e.code in (404, 403, 401):
                raise
            last = e
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            last = e
        time.sleep(2 ** k)
    raise RuntimeError(f"falhou: {url} ({last})")


def _cache_path(uuid):
    return os.path.join(CACHE, uuid[:2], uuid + ".json.gz")


def _escolhe_txt(bundles):
    """O .txt que corresponde ao PDF principal: fora versões antigas ('_versao0'), o maior."""
    txts = []
    for b in bundles:
        if b.get("name") != "TEXT":
            continue
        for bs in b.get("_embedded", {}).get("bitstreams", {}).get("_embedded", {}).get("bitstreams", []):
            txts.append(bs)
    if not txts:
        return None
    def chave(bs):
        nome = bs.get("name", "").lower()
        return (bool(re.search(r"vers[aã]o\s*0|_v0\b|antig", nome)), -(bs.get("sizeBytes") or 0), nome)
    return sorted(txts, key=chave)[0]


def colhe_um(uuid):
    cp = _cache_path(uuid)
    if os.path.exists(cp):
        return "cache"
    rec = {"uuid": uuid}
    try:
        b = json.loads(_get(f"{API}/items/{uuid}/bundles?embed=bitstreams&size=50"))
        bs = _escolhe_txt(b.get("_embedded", {}).get("bundles", []))
        if bs is None:
            rec["sem_texto"] = True
        else:
            url = f"{API}/bitstreams/{bs['uuid']}/content"
            tam = bs.get("sizeBytes") or 0
            rec.update(arquivo=bs.get("name"), tamanho=tam)
            if tam and tam > MAX_FULL:
                rec["cabeca"] = _get(url, f"bytes=0-{PARTE - 1}").decode("utf-8", "replace")
                rec["cauda"] = _get(url, f"bytes=-{PARTE}").decode("utf-8", "replace")
                rec["completo"] = False
            else:
                rec["texto"] = _get(url).decode("utf-8", "replace")
                rec["completo"] = True
    except urllib.error.HTTPError as e:
        rec["erro"] = f"HTTP {e.code}"
    except RuntimeError as e:
        return f"falha: {e}"          # não grava: tenta de novo na próxima rodada
    os.makedirs(os.path.dirname(cp), exist_ok=True)
    tmp = cp + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        json.dump(rec, f, ensure_ascii=False)
    os.replace(tmp, cp)
    return "ok"


def colhe(uuids):
    falta = [u for u in uuids if not os.path.exists(_cache_path(u))]
    print(f"textos: {len(uuids) - len(falta)} em cache, {len(falta)} a colher "
          f"({WORKERS} em paralelo)", file=sys.stderr, flush=True)
    cont = collections.Counter()
    lock = threading.Lock()
    t0 = time.time()
    with cf.ThreadPoolExecutor(WORKERS) as ex:
        for i, r in enumerate(ex.map(colhe_um, falta), 1):
            with lock:
                cont[r.split(":")[0]] += 1
            if i % 100 == 0 or i == len(falta):
                taxa = i / max(time.time() - t0, 1e-9)
                resto = (len(falta) - i) / max(taxa, 1e-9) / 60
                print(f"  {i}/{len(falta)} · {dict(cont)} · ~{resto:.0f} min restantes",
                      file=sys.stderr, flush=True)
    return cont


# ───────────────────────────── 2. extração ─────────────────────────────

def paragrafos(txt):
    """Blocos separados por linha em branco; linhas quebradas viram uma só."""
    txt = txt.replace("\r\n", "\n").replace("\r", "\n").replace("\f", "\n\n")
    out = []
    for bloco in re.split(r"\n\s*\n", txt):
        linhas = [ln.strip() for ln in bloco.split("\n") if ln.strip()]
        if not linhas:
            continue
        s = ""
        for ln in linhas:
            if s.endswith("-") and not s.endswith(" -") and ln[:1].islower():
                s = s[:-1] + ln                     # hifenização de fim de linha
            else:
                s = (s + " " + ln) if s else ln
        out.append(re.sub(r"\s+", " ", s).strip())
    return out


RE_REF_TITULO = re.compile(r"^(refer[eê]ncias(\s+bibliogr[aá]ficas)?|bibliografia(\s+complementar)?|"
                           r"references|bibliography|obras consultadas)\s*$", re.I)
RE_SUMARIO = re.compile(r"\.{5,}|…{2,}")
RE_REF_ENTRADA = re.compile(r"^[A-ZÀ-Ý][A-ZÀ-Ý'\- ]{2,},\s+[A-ZÀ-Ý]")       # SOBRENOME, Nome
RE_URL = re.compile(r"https?://|www\.|doi\.org", re.I)
EXPEDIENTE = re.compile(r"(é permitida a reprodução|as opiniões emitidas|ministério do planejamento|"
                        r"ouvidoria|como citar|ficha catalográfica|isbn|issn|todos os direitos|"
                        r"as publicações do ipea estão disponíveis|fundação pública vinculada)", re.I)


def e_prosa(p):
    """Parágrafo de texto corrido: frase completa, palavras de verdade, sem cara de lista."""
    if len(p) < 280 or RE_SUMARIO.search(p) or EXPEDIENTE.search(p):
        return False
    palavras = p.split()
    if len(palavras) < 45:
        return False
    alfa = sum(1 for w in palavras if re.fullmatch(r"[^\W\d_][\w\-'’]*[,.;:!?)]?", w))
    if alfa / len(palavras) < 0.75:
        return False
    if sum(c.isdigit() for c in p) / len(p) > 0.08:
        return False
    if len(RE_URL.findall(p)) > 1 or RE_REF_ENTRADA.match(p) or p.count("=") >= 3:
        return False
    if re.match(r"(fonte|elabora[cç][aã]o|nota|obs)\s*[:.]", p, re.I):
        return False
    if sum(1 for c in p if c.isupper()) / max(1, sum(c.isalpha() for c in p)) > 0.25:
        return False                                  # caixa alta: título, cabeçalho
    return p.rstrip()[-1:] in ".!?:;)\"”»"


def _corta_referencias(ps):
    """Tudo antes do ÚLTIMO título de referências (o corpo termina ali)."""
    idx = [i for i, p in enumerate(ps) if RE_REF_TITULO.match(p.strip(" .:0123456789"))]
    if idx and idx[-1] > len(ps) * 0.3:
        return ps[:idx[-1]]
    return ps


# minibios: "Técnico de planejamento e pesquisa na Diretoria de ... (Diset/Ipea). E-mail: ..."
RE_PAPEL = re.compile(
    r"(t[ée]cnic[oa] de planejamento e pesquisa|especialista em pol[ií]ticas p[uú]blicas|"
    r"analista de planejamento|pesquisador[a]?(\s+(bolsista|visitante|associad[oa]|do pnpd|"
    r"do ipea|colaborador[a]?))?|bolsista|assistente de pesquisa|professor[a]?|"
    r"diretor[a]?(-adjunt[oa])?|coordenador[a]?(-geral)?|consultor[a]?|"
    r"doutorand[oa]|mestrand[oa]|estagi[aá]ri[oa])", re.I)
RE_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.\s?[\w-]+)+")
SIGLAS = ["Diest", "Diset", "Dimac", "Dirur", "Disoc", "Dinte", "Dides", "Ditec", "Presi"]
NOMES_DIR = [
    ("Diest", r"estado, das institui[cç][oõ]es e da democracia"),
    ("Diset", r"pol[ií]ticas setoriais|inova[cç][aã]o,? regula[cç][aã]o e infraestrutura"),
    ("Dimac", r"pol[ií]ticas macroecon[oô]micas"),
    ("Dirur", r"regionais,? urbanas e ambientais"),
    ("Disoc", r"pol[ií]ticas sociais"),
    ("Dinte", r"rela[cç][oõ]es (econ[oô]micas e pol[ií]ticas )?internacionais"),
    ("Dides", r"desenvolvimento institucional"),
]


def vinculo(t):
    t = t.lower()
    if re.search(r"bolsista|pnpd|subprograma de pesquisa|programa de incentivo|pesquisador[a]? associad", t):
        return "bolsista/associado"
    if re.search(r"pesquisador[a]? visitante", t):
        return "visitante"
    if re.search(r"t[ée]cnic[oa] de planejamento e pesquisa", t):
        return "servidor (TPP)"
    if re.search(r"especialista em pol[ií]ticas|carreira de pol[ií]ticas p[uú]blicas|analista de planejamento|"
                 r"cedid|requisitad|em exerc[ií]cio n", t):
        return "servidor (outra carreira)"
    if re.search(r"assistente de pesquisa|estagi", t):
        return "assistente/estagiário"
    if "ipea" in t or any(re.search(r, t) for _, r in NOMES_DIR) or re.search(r"\bdi(est|set|mac|rur|soc|nte)\b", t):
        if re.search(r"\b(diretor|diretora|coordenador|coordenadora)(-\w+)?\b", t):
            return "dirigente no Ipea (carreira não declarada)"
        return "ipea (vínculo não declarado)"
    return "externo"


def diretorias(t):
    achou = []
    for s in SIGLAS:
        if re.search(rf"\b{s}\b", t, re.I):
            achou.append(s.capitalize() if s != "Presi" else "Presidência")
    for s, r in NOMES_DIR:
        if s not in achou and re.search(r, t, re.I):
            achou.append(s)
    return achou


RE_NOTA = re.compile(r"(?:^|\s)(?:\d{1,2}|[*¹²³⁴⁵†‡]+)[.)]?\s+(?=[A-ZÀ-Ý])")
NAO_BIO = re.compile(r"^(doi|fonte|elabora|agrade|the authors|os autores agrade|este (texto|artigo|estudo|trabalho)"
                     r"|esta (nota|pesquisa)|o presente|os cap[ií]tulos|os diretores"
                     # 2026-10-11: agradecimentos que não abrem com "agrade", e cabeçalhos de equipe
                     r"|(os|as) autor[ae]s agradec|a equipe agradec|equipe t[eé]cnica|radar\s*:"
                     # expediente e menção no corpo: nome de diretoria solto, lista de dirigentes
                     r"|diretorias?\b|as diretorias|diretor[a]? de estudos e pol|o (primeiro|segundo|terceiro) )", re.I)
# Depois deste cabeçalho, o que vem são pareceristas, não autores (livros do Ipea).
RE_PARECER = re.compile(r"^(pareceristas?|revisores|comit[eê] editorial)\b", re.I)


def _notas(p):
    """Separa rodapés numerados que a extração colou num bloco só ('1. DOI: … 2. Professor …')."""
    cortes = [m.start() for m in RE_NOTA.finditer(p)]
    if len(cortes) < 2:
        return [p]
    return [p[a:b].strip() for a, b in zip(cortes, cortes[1:] + [len(p)]) if p[a:b].strip()]


def minibios(ps_cabeca):
    """Parágrafos da cabeça que descrevem um autor. Guarda o texto como está e o que dá para ler."""
    out, vistos = [], set()
    for i, bloco in enumerate(ps_cabeca):
        anterior = ps_cabeca[i - 1] if i else ""
        if RE_PARECER.match(bloco.strip()):
            break                      # dali em diante são pareceristas
        bloco = re.split(r"\b(?:PARECERISTAS|Pareceristas)\b", bloco)[0]
        for p in _notas(bloco):
            p = re.sub(r"^(?:\d{1,2}|[*¹²³⁴⁵†‡•]+)[.)]?\s*", "", p).strip()
            tem_email = bool(RE_EMAIL.search(p))
            if not p or p in vistos or NAO_BIO.match(p) or not RE_PAPEL.search(p):
                continue
            if len(p) > (900 if tem_email else 450) or (e_prosa(p) and not tem_email):
                continue
            if not re.search(r"ipea|e-?mail|universidade|instituto|faculdade|minist[ée]rio|\bdi(est|set|mac|rur|soc|nte)\b",
                             p, re.I):
                continue
            vistos.add(p)
            m = RE_PAPEL.search(p)
            nome = p[:m.start()].strip(" .,;:-–—()•*")
            if (not re.fullmatch(r"[A-ZÀ-Ý][\w'’.\- ]+", nome or "-") or len(nome.split()) > 8
                    or len(nome.split()) < 2):
                nome = ""
            if not nome and re.fullmatch(r"(?:[A-ZÀ-Ý][\w'’.\-]*|d[aeo]s?|e)(?: (?:[A-ZÀ-Ý][\w'’.\-]*|d[aeo]s?|e)){1,7}",
                                         anterior.strip(" *¹²³0123456789")):
                nome = anterior.strip(" *¹²³0123456789")
            emails = [re.sub(r"\s", "", e).rstrip(".") for e in RE_EMAIL.findall(p)]
            out.append({"texto": p, "nome": nome or None, "vinculo": vinculo(p),
                        "diretorias": diretorias(p), "emails": emails})
    return out


def _norm(p):
    p = unicodedata.normalize("NFKD", p.lower())
    p = "".join(c for c in p if not unicodedata.combining(c))
    return hashlib.sha1(re.sub(r"[\W\d_]+", " ", p).strip().encode()).hexdigest()[:16]


RE_REF_INICIO = re.compile(r"^(_{3,}|[A-ZÀ-Ý][A-ZÀ-Ý'\- ]{1,},|[A-ZÀ-Ý][\w'\- ]+,\s+[A-ZÀ-Ý][\w.]*[.,]|"
                           r"[A-ZÀ-Ý]{2,}[A-ZÀ-Ý ]*[.(–-])")
RE_ANO = re.compile(r"\b(1[89]\d\d|20[0-3]\d)[a-z]?\b")
RE_DOI = re.compile(r"10\.\d{4,9}/[^\s<>\]\)\"]+")
RE_INTERNA = re.compile(r"\bipea\b|texto para discuss|10\.38116|boletim (de )?(an[aá]lise|radar|mercado de trabalho)|"
                        r"planejamento e pol[ií]ticas p[uú]blicas|pesquisa e planejamento econ[oô]mico", re.I)


RE_NAO_REF = re.compile(r"livraria@ipea|SBS\s*[–-]\s*Quadra|publicad[oa] neste volume|editorial@ipea", re.I)


def referencias(ps):
    """Entradas da última seção de referências (até apêndice ou anexo), com o que dá para ler."""
    idx = [i for i, p in enumerate(ps) if RE_REF_TITULO.match(p.strip(" .:0123456789"))]
    if not idx:
        return []
    entradas = []
    for p in ps[idx[-1] + 1:]:
        if re.match(r"^(ap[eê]ndice|anexo|appendix)\b", p, re.I) or RE_SUMARIO.search(p):
            break
        if RE_REF_INICIO.match(p) or not entradas:
            entradas.append(p)
        elif len(entradas[-1]) < 600:
            entradas[-1] += " " + p            # entrada quebrada em mais de um bloco
    out, autor_ant = [], None
    for e in entradas[:400]:
        if len(e) < 25 or not RE_ANO.search(e) or RE_NAO_REF.search(e):
            continue
        m = re.match(r"^(_{3,})|^([^,.(]{2,60})[,.(]", e)
        autor = autor_ant if (m and m.group(1)) else (m.group(2).strip() if m else None)
        autor_ant = autor
        ano = RE_ANO.search(e).group(1)
        doi = RE_DOI.search(e)
        out.append({"texto": e, "primeiro_autor": autor, "ano": int(ano),
                    "doi": doi.group(0).rstrip(".,;") if doi else None,
                    "interna": bool(RE_INTERNA.search(e))})
    return out


def _unicas(ps):
    """Fora parágrafos que se repetem dentro da própria obra (legendas, cabeçalhos corridos)."""
    n = collections.Counter(_norm(p) for p in ps)
    return [p for p in ps if n[_norm(p)] == 1]


# Livros põem as notas sobre os autores no fim, não na cabeça (2026-10-11). Só os títulos que
# anunciam minibios; listas de "Autores"/"Colaboradores" trazem instituição, não diretoria.
RE_NOTAS_BIO = re.compile(r"^(notas? biogr[aá]ficas?|sobre (os|as) autor[ae]s|notas sobre (os|as) autor[ae]s|"
                          r"sobre (os|as) (organizador[ae]s|colaborador[ae]s))\s*$", re.I)


def _notas_do_fim(ps):
    idx = [i for i, p in enumerate(ps) if RE_NOTAS_BIO.match(p.strip(" .:0123456789"))]
    return ps[idx[-1] + 1: idx[-1] + 120] if idx else []


def extrai_um(rec):
    if "texto" in rec:
        ps = paragrafos(rec["texto"])
        cab, corpo = ps[: max(60, len(ps) // 4)], _corta_referencias(ps)
        prosas = _unicas([p for p in corpo if e_prosa(p)])
        refs = referencias(ps)
        ini, fim = prosas[:N_CAND], prosas[-N_CAND:]
    elif "cabeca" in rec:
        pc, pt = paragrafos(rec["cabeca"]), _corta_referencias(paragrafos(rec["cauda"]))
        cab = pc[:120]
        ini = _unicas([p for p in pc if e_prosa(p)])[:N_CAND]
        fim = _unicas([p for p in pt if e_prosa(p)])[-N_CAND:]
        prosas = None
        refs = referencias(paragrafos(rec["cauda"]))
    else:
        return None
    return {"uuid": rec["uuid"], "arquivo": rec.get("arquivo"), "tamanho": rec.get("tamanho"),
            "completo": rec.get("completo"), "n_prosas": len(prosas) if prosas is not None else None,
            "_ini": ini, "_fim": fim, "minibios": minibios(cab + _notas_do_fim(ps if "texto" in rec
                                                             else paragrafos(rec["cauda"]))),
            "referencias": refs}


def _sem_acento(t):
    t = unicodedata.normalize("NFKD", t.lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def _partes_do_nome(a):
    """(sobrenome principal, primeiro prenome), em 'Sobrenome, Prenome' ou em 'Prenome Sobrenome'.

    Até 2026-10-11 só o formato com vírgula funcionava: 'Sérgio Fonseca Ferreira' virava
    sobrenome inteiro sem prenome, e a minibio nunca casava pelo nome."""
    suf = ("junior", "filho", "neto", "sobrinho")
    if "," in a:
        sob, _, nom = a.partition(",")
        sob_t = [w for w in re.findall(r"\w+", _sem_acento(sob)) if len(w) > 2 and w not in suf]
        nom_t = [w for w in re.findall(r"\w+", _sem_acento(nom)) if len(w) > 2]
    else:
        t = [w for w in re.findall(r"\w+", _sem_acento(re.sub(r"\(.*?\)", "", a))) if len(w) > 2]
        sob_t = [w for w in t[1:] if w not in suf and w not in ("dos", "das", "der", "van", "von")]
        nom_t = t[:1]
    return (sob_t[-1] if sob_t else None, nom_t[0] if nom_t else None)


def atribui(bios, autores, coordenadores=None):
    """Liga cada minibio a um autor da ficha da obra (dc.contributor.author).

    1º pelo nome: sobrenome principal e primeiro nome do autor aparecem no texto da minibio
       ou na linha de nome que a precede → como = "nome".
    2º pela ordem: se sobram tantas minibios quanto autores, a k-ésima vai para o k-ésimo
       (rodapés numerados seguem a ordem da autoria) → como = "ordem", confiança menor.
    """
    cands = [(a, *_partes_do_nome(a)) for a in autores or []]
    livres = list(range(len(cands)))
    for b in bios:
        alvo = _sem_acento((b.get("nome") or "") + " " + b["texto"][:200] + " "
                           + " ".join(re.sub(r"[._-]", " ", e.split("@")[0]) for e in b["emails"]))
        for k in list(livres):
            a, sob, nom = cands[k]
            if sob and nom and re.search(rf"\b{sob}\b", alvo) and re.search(rf"\b{nom}\b", alvo):
                b["autor"], b["como"] = a, "nome"
                livres.remove(k)
                break
    # coordenador de livro também assina minibio: entra só pelo nome, nunca pela ordem
    for b in bios:
        if "autor" in b:
            continue
        alvo = _sem_acento((b.get("nome") or "") + " " + b["texto"][:200])
        for c in coordenadores or []:
            c = re.sub(r"\((coordenador|organizador|editor)[a]?\)", "", c, flags=re.I).strip()
            sob, nom = _partes_do_nome(c)
            if sob and nom and re.search(rf"\b{sob}\b", alvo) and re.search(rf"\b{nom}\b", alvo):
                b["autor"], b["como"] = c, "nome-coordenacao"
                break
    resto = [b for b in bios if "autor" not in b and not b.get("nome")]   # minibio com outro nome não vai por ordem
    if resto and len(resto) == len(livres) and not any("autor" not in b and b.get("nome") for b in bios):
        for b, k in zip(resto, livres):
            b["autor"], b["como"] = cands[k][0], "ordem"
    for b in bios:
        b.setdefault("autor", None)
        b.setdefault("como", None)


# ───────────────────────────── 3. seleção ─────────────────────────────

def seleciona(regs):
    freq = collections.Counter()
    for r in regs:
        for h in {_norm(p) for p in r["_ini"] + r["_fim"]}:
            freq[h] += 1
    rep = {h for h, n in freq.items() if n >= REPETIDO}
    for r in regs:
        ini = [p for p in r.pop("_ini") if _norm(p) not in rep]
        fim = [p for p in r.pop("_fim") if _norm(p) not in rep]
        r["primeiras"] = ini[:N_SEL]
        # sem sobreposição com as primeiras quando a obra é curta
        r["ultimas"] = [p for p in fim if p not in r["primeiras"]][-N_SEL:]
    return len(rep)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--so-extrair", action="store_true")
    ap.add_argument("--amostra", type=int, default=0)
    a = ap.parse_args()

    meta = {}
    with gzip.open(ITEMS, "rt", encoding="utf-8") as f:
        for ln in f:
            it = json.loads(ln)
            meta[it["uuid"]] = it
    uuids = sorted(meta)
    if a.amostra:
        import random
        uuids = sorted(random.Random(7).sample(uuids, a.amostra))
    if not a.so_extrair:
        colhe(uuids)

    regs, sem, erro = [], 0, 0
    for u in uuids:
        cp = _cache_path(u)
        if not os.path.exists(cp):
            continue
        with gzip.open(cp, "rt", encoding="utf-8") as f:
            rec = json.load(f)
        if rec.get("sem_texto"):
            sem += 1
            continue
        if rec.get("erro"):
            erro += 1
            continue
        r = extrai_um(rec)
        if r:
            atribui(r["minibios"], meta[u].get("authors"), meta[u].get("coordinators"))
            regs.append(r)
    n_rep = seleciona(regs)

    with gzip.GzipFile(OUT + ".tmp", "wb", mtime=0) as gz, \
            io.TextIOWrapper(gz, encoding="utf-8", newline="\n") as f:
        for r in regs:
            f.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")
    os.replace(OUT + ".tmp", OUT)

    def dec(u):
        y = re.match(r"\d{4}", str((meta[u].get("date") or [""])[0]))
        return f"{y.group(0)[:3]}0s" if y else "sem data"
    por_tipo, por_dec = collections.Counter(), collections.Counter()
    vinc, dirs, com_bio = collections.Counter(), collections.Counter(), 0
    for r in regs:
        t = (meta[r["uuid"]].get("type") or ["sem tipo"])[0]
        por_tipo[(t, bool(r["primeiras"]), bool(r["minibios"]))] += 1
        por_dec[(dec(r["uuid"]), bool(r["primeiras"]))] += 1
        com_bio += bool(r["minibios"])
        for b in r["minibios"]:
            vinc[b["vinculo"]] += 1
            for d in b["diretorias"]:
                dirs[d] += 1
    resumo = {
        "_doc": "Cobertura de data/textos.jsonl.gz. Gerado por src/textos.py a partir do pacote TEXT "
                "do DSpace do Ipea. Minibio = parágrafo da cabeça da obra que descreve um autor; "
                "vínculo e diretoria lidos por expressão regular sobre o texto da própria obra.",
        "obras_consultadas": len(uuids), "com_texto": len(regs), "sem_pacote_text": sem,
        "com_erro": erro, "paragrafos_institucionais_descartados": n_rep,
        "com_5_primeiras": sum(len(r["primeiras"]) == N_SEL for r in regs),
        "com_5_ultimas": sum(len(r["ultimas"]) == N_SEL for r in regs),
        "com_minibio": com_bio,
        "com_referencias": sum(bool(r["referencias"]) for r in regs),
        "referencias": sum(len(r["referencias"]) for r in regs),
        "referencias_internas_ipea": sum(x["interna"] for r in regs for x in r["referencias"]),
        "referencias_com_doi": sum(bool(x["doi"]) for r in regs for x in r["referencias"]),
        "minibios_ligadas_a_autor": dict(collections.Counter(b["como"] or "não ligada" for r in regs for b in r["minibios"])),
        "minibios_por_vinculo": dict(sorted(vinc.items(), key=lambda kv: (-kv[1], kv[0]))),
        "minibios_por_diretoria": dict(sorted(dirs.items(), key=lambda kv: (-kv[1], kv[0]))),
        "por_tipo": [{"tipo": t, "com_prosa": p, "com_minibio": m, "n": n}
                     for (t, p, m), n in sorted(por_tipo.items(), key=lambda kv: (-kv[1], str(kv[0])))],
        "por_decada": [{"decada": d, "com_prosa": p, "n": n}
                       for (d, p), n in sorted(por_dec.items())],
    }
    with open(RESUMO, "w", encoding="utf-8", newline="\n") as f:
        json.dump(resumo, f, ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in resumo.items() if not isinstance(v, (list, dict)) or k.startswith("minibios")},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
