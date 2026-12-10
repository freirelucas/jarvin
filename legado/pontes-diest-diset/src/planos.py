"""Camada de planejamento: os instrumentos federais de longo prazo, colhidos na fonte oficial.

Por que este módulo existe. A camada de planejamento (METODO §1, três camadas desde 2026-10-06)
vivia em `data/planos_objetivos.json`: 37 objetivos de cinco planos, lidos em publicações do
Ipea SOBRE os planos (fonte secundária), com quinze planos que falharam na colheita e nunca
foram retomados. O PPA, por exemplo, tinha quatro objetivos tirados de um estudo sobre
igualdade de gênero. Este módulo refaz a camada a partir das fontes primárias, plano a plano,
e verifica cada item contra o texto da fonte.

Como funciona.

  registro   data/planos/registro/<SIGLA>.json — curado, um arquivo por instrumento: nome,
             ato normativo, órgão, horizonte, situação, fontes (URL oficial) e a estrutura
             declarada do instrumento (eixos, missões, objetivos, metas...) em dois modos:
               "itens":  transcrição literal, com nível, número e pai;
               "regras": expressão regular aplicada ao texto da fonte, para listas longas.
  colheita   `--colhe`: baixa cada fonte (PDF ou HTML) e guarda o TEXTO em
             data/planos/textos/<SIGLA>__<fonte>.txt.gz (versionado; o PDF bruto fica em
             data/planos/brutos/, fora do git). PDF passa por `pdftotext` (poppler), com a
             quebra de página preservada para se saber a página de cada item.
  extração   (padrão, sem rede): lê registro e textos e escreve data/planos_itens.json.
  verificação  cada item precisa aparecer LITERALMENTE no texto da sua fonte (após
             normalização de acento, caixa, espaço, hifenização e aspas). O que não aparece
             não entra: vai para `nao_verificados`, com o trecho mais parecido da fonte.
             É a regra 1 do projeto ("só dado real") posta em teste.

Nada aqui interpreta o plano: o módulo guarda o que o plano diz e onde diz. A leitura dos
itens por tema é de src/mapa_tematico.py (o mapa, sem déficit).

Uso:
  python src/planos.py --colhe [SIGLA ...]     # rede: baixa o que falta (--refaz baixa de novo)
  python src/planos.py                         # extrai e verifica tudo → data/planos_itens.json
  python src/planos.py --verifica SIGLA        # relatório de verificação de um instrumento
  python src/planos.py --texto SIGLA [FONTE] [--pagina N] [--busca REGEX]   # lê a fonte
"""
import argparse
import datetime
import difflib
import gzip
import hashlib
import html.parser
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.request

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(RAIZ, "data")
BASE = os.path.join(DATA, "planos")
REGISTRO = os.path.join(BASE, "registro")
TEXTOS = os.path.join(BASE, "textos")
BRUTOS = os.path.join(BASE, "brutos")
SAIDA = os.path.join(DATA, "planos_itens.json")
# LexML é a referência oficial do ato que institui cada instrumento (decisão do responsável,
# 2026-10-27; METODO §55). A identificação é a URN do LexML; a conferência é feita na API pública
# do normas.leg.br, que resolve a mesma URN (o portal do LexML responde a este agente com
# verificação anti-robô, que não se contorna). Resultado em data/planos/lexml.json.
LEXML = os.path.join(BASE, "lexml.json")
LEXML_URN = "https://www.lexml.gov.br/urn/"
NORMAS_API = "https://normas.leg.br/api/public/normas?tipo_documento=maior-detalhe&urn="
TIPOS_LEXML = {"lei": "lei", "decreto": "decreto", "lei complementar": "lei.complementar"}
UA = "pontes-diest-diset/0.1 (pesquisa sobre planejamento publico; Ipea)"
PAUSA = float(os.environ.get("PLANOS_PAUSA", "1.0"))

SITUACOES = {"vigente", "em_elaboracao", "encerrado", "substituido", "revogado"}
CAMADAS = {"governo", "ipea", "exterior"}
# obrigação internacional (Agenda 2030, NDC, Sendai) é planejamento de governo de longo prazo com
# rótulo próprio, não camada à parte (decisão do responsável, 2026-10-12)
NATUREZAS = {"nacional", "obrigacao_internacional", "institucional"}
TIPOS = {"plano", "estrategia", "politica", "programa", "agenda", "compromisso", "lei", "decreto"}


# ── normalização: a mesma para o item e para a fonte ──────────────────────────
TROCAS = str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'", "«": '"',
                        "»": '"', "–": "-", "—": "-", "−": "-", " ": " ",
                        "­": "", "ﬁ": "fi", "ﬂ": "fl", "•": " ", "": " "})


def normaliza(s):
    """Para comparar transcrição e fonte: sem acento, minúsculo, espaço único, sem hífen de
    quebra de linha, aspas e travessões unificados, pontuação final solta."""
    s = (s or "").translate(TROCAS)
    # Ligadura "ti" que o pdftotext não decodifica (Brasil Sem Fome, PNSP): sai U+FFFD entre
    # duas letras ("Iden\ufffdficar"). Fora de palavra (o marcador solto do Plansab) fica como está.
    s = re.sub(r"(?<=[^\W\d_])\ufffd(?=[^\W\d_])", "ti", s)
    s = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", s)            # hifenização de fim de linha
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"\s+", " ", s.lower())
    s = re.sub(r"\s+([,.;:!?)\]])", r"\1", s)               # espaço antes de pontuação
    s = re.sub(r"([(\[])\s+", r"\1", s)
    return s.strip()


def _sem_pontuacao_final(s):
    return re.sub(r"[\s.;:,]+$", "", s)


# ── colheita ──────────────────────────────────────────────────────────────────
class _Html(html.parser.HTMLParser):
    BLOCOS = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section",
              "article", "td", "th", "table", "ul", "ol", "dt", "dd", "blockquote", "header"}
    FORA = {"script", "style", "noscript", "nav", "footer", "svg"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.partes, self._fora = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.FORA:
            self._fora += 1
        elif tag in self.BLOCOS:
            self.partes.append("\n")

    def handle_endtag(self, tag):
        if tag in self.FORA:
            self._fora = max(0, self._fora - 1)
        elif tag in self.BLOCOS:
            self.partes.append("\n")

    def handle_data(self, d):
        if not self._fora:
            self.partes.append(d)


def html_para_texto(b):
    txt = b.decode("utf-8", "replace")
    m = re.search(r'charset=["\']?([\w-]+)', txt[:3000], re.I)
    if m and m.group(1).lower() not in ("utf-8", "utf8"):
        try:
            txt = b.decode(m.group(1), "replace")
        except LookupError:
            pass
    p = _Html()
    p.feed(txt)
    t = "".join(p.partes)
    t = re.sub(r"[ \t]+", " ", t)
    return re.sub(r"\n\s*\n+", "\n\n", t).strip()


def pdf_para_texto(caminho):
    if not shutil.which("pdftotext"):
        raise RuntimeError("pdftotext (poppler) não está instalado: o PDF não pode virar texto")
    r = subprocess.run(["pdftotext", "-enc", "UTF-8", caminho, "-"], capture_output=True, timeout=600)
    if r.returncode != 0:
        raise RuntimeError(f"pdftotext falhou: {r.stderr.decode('utf-8', 'replace')[:200]}")
    return r.stdout.decode("utf-8", "replace")


def baixa(url, tentativas=4):
    ultimo = None
    for k in range(tentativas):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
            with urllib.request.urlopen(req, timeout=180) as r:
                return r.read(), r.headers.get("Content-Type", ""), r.geturl()
        except urllib.error.HTTPError as e:
            if e.code in (403, 404, 410):
                raise
            ultimo = e
        except Exception as e:  # noqa: BLE001 — rede: guarda e tenta de novo
            ultimo = e
        time.sleep(2 * (k + 1))
    raise ultimo


def caminho_texto(sigla, fid):
    return os.path.join(TEXTOS, f"{sigla}__{fid}.txt.gz")


def colhe_fonte(sigla, f, refaz=False):
    destino = caminho_texto(sigla, f["id"])
    if os.path.exists(destino) and not refaz:
        return "em cache"
    os.makedirs(TEXTOS, exist_ok=True)
    os.makedirs(BRUTOS, exist_ok=True)
    b, ctype, final = baixa(f["url"])
    eh_pdf = b[:5] == b"%PDF-" or "pdf" in ctype.lower() or f.get("formato") == "pdf"
    sha = hashlib.sha256(b).hexdigest()
    bruto = os.path.join(BRUTOS, f"{sigla}__{f['id']}.{'pdf' if eh_pdf else 'html'}")
    with open(bruto, "wb") as fh:
        fh.write(b)
    texto = pdf_para_texto(bruto) if eh_pdf else html_para_texto(b)
    if len(normaliza(texto)) < 200:
        raise RuntimeError(f"fonte sem texto útil ({len(texto)} caracteres; PDF de imagem ou página dinâmica?)")
    meta = {"url": f["url"], "url_final": final, "formato": "pdf" if eh_pdf else "html",
            "bytes": len(b), "sha256": sha, "paginas": texto.count("\f") + 1 if eh_pdf else None,
            "coletado_em": datetime.date.today().isoformat()}
    with gzip.open(destino, "wt", encoding="utf-8") as fh:
        fh.write(json.dumps(meta, ensure_ascii=False) + "\n" + texto)
    return f"{meta['formato']}, {meta['bytes']:,} bytes, {meta['paginas'] or '-'} páginas"


def le_texto(sigla, fid):
    p = caminho_texto(sigla, fid)
    if not os.path.exists(p):
        return None, None
    with gzip.open(p, "rt", encoding="utf-8") as fh:
        meta = json.loads(fh.readline())
        return meta, fh.read()


# ── registro ──────────────────────────────────────────────────────────────────
def registros(siglas=None):
    out = {}
    if not os.path.isdir(REGISTRO):
        return out
    for nome in sorted(os.listdir(REGISTRO)):
        if not nome.endswith(".json"):
            continue
        with open(os.path.join(REGISTRO, nome), encoding="utf-8") as fh:
            r = json.load(fh)
        if siglas and r["sigla"] not in siglas:
            continue
        out[r["sigla"]] = r
    return out


def valida_registro(r):
    """Erros de forma do registro (não de conteúdo): campos, ids, pais, fontes."""
    erros = []
    for c in ("sigla", "nome", "camada", "situacao", "fontes"):
        if c not in r:
            erros.append(f"falta o campo {c}")
    if r.get("situacao") not in SITUACOES:
        erros.append(f"situacao fora de {sorted(SITUACOES)}")
    if r.get("camada") not in CAMADAS:
        erros.append(f"camada fora de {sorted(CAMADAS)}")
    if r.get("natureza") not in NATUREZAS:
        erros.append(f"natureza fora de {sorted(NATUREZAS)}")
    if r.get("tipo") and r["tipo"] not in TIPOS:
        erros.append(f"tipo fora de {sorted(TIPOS)}")
    fids = [f.get("id") for f in r.get("fontes", [])]
    if len(fids) != len(set(fids)):
        erros.append("id de fonte repetido")
    ids = [i.get("id") for i in r.get("itens", [])]
    if len(ids) != len(set(ids)):
        erros.append("id de item repetido: " + ", ".join(sorted({i for i in ids if ids.count(i) > 1})))
    for i in r.get("itens", []):
        if i.get("fonte") not in fids:
            erros.append(f"item {i.get('id')}: fonte {i.get('fonte')} não declarada")
        if i.get("pai") and i["pai"] not in ids:
            erros.append(f"item {i.get('id')}: pai {i['pai']} não existe")
        if not (i.get("enunciado") or "").strip():
            erros.append(f"item {i.get('id')}: enunciado vazio")
        if not i.get("nivel"):
            erros.append(f"item {i.get('id')}: sem nível")
    for g in r.get("regras", []):
        if g.get("fonte") not in fids:
            erros.append(f"regra {g.get('nivel')}: fonte não declarada")
        try:
            re.compile(g.get("padrao", ""))
        except re.error as e:
            erros.append(f"regra {g.get('nivel')}: padrão inválido ({e})")
    return erros


# ── extração e verificação ────────────────────────────────────────────────────
class Fonte:
    """Texto de uma fonte, normalizado, com o mapa de páginas."""

    def __init__(self, meta, texto):
        self.meta = meta
        self.texto = texto
        paginas = texto.split("\f")
        self.norm_pag = [normaliza(p) for p in paginas]
        self.norm = " ".join(self.norm_pag)
        self.inicio_pag, k = [], 0
        for p in self.norm_pag:
            self.inicio_pag.append(k)
            k += len(p) + 1

    def acha(self, enunciado):
        """Posição do enunciado normalizado no texto normalizado, ou -1."""
        e = _sem_pontuacao_final(normaliza(enunciado))
        return self.norm.find(e) if e else -1

    def pagina(self, pos):
        if pos < 0 or self.meta.get("formato") != "pdf":
            return None
        n = 0
        for k, ini in enumerate(self.inicio_pag):
            if ini <= pos:
                n = k
        return n + 1

    def parecido(self, enunciado):
        """O trecho da fonte mais parecido com o enunciado, para quem corrige a transcrição."""
        e = _sem_pontuacao_final(normaliza(enunciado))
        if not e:
            return None
        cab = e[:40]
        melhor, nota = None, 0.0
        # candidatos: posições onde começa algo parecido com o início do enunciado
        palavras = cab.split()[:3]
        alvo = " ".join(palavras)
        pos = [m.start() for m in re.finditer(re.escape(palavras[0]), self.norm)][:400] if palavras else []
        for p in pos:
            trecho = self.norm[p:p + len(e) + 20]
            r = difflib.SequenceMatcher(None, e, trecho[:len(e)]).ratio()
            if r > nota:
                melhor, nota = trecho[:len(e) + 20], r
        if melhor is None and alvo:
            return None
        return {"razao": round(nota, 3), "trecho": melhor}


def aplica_regras(r, fontes):
    """Itens gerados por expressão regular sobre o texto CRU (espaço colapsado); o enunciado é
    o trecho da fonte, logo verificável por construção."""
    itens = []
    for g in r.get("regras", []):
        f = fontes.get(g["fonte"])
        if f is None:
            continue
        cru = re.sub(r"[ \t]*\n[ \t]*", "\n", f.texto.replace("\f", "\n"))
        if g.get("colapsa_linhas", True):
            cru = re.sub(r"(?<![.;:])\n(?!\n)", " ", cru)
        ini, fim = 0, len(cru)
        if g.get("inicio"):
            m = re.search(g["inicio"], cru, re.S | re.I)
            if not m:
                continue
            ini = m.end()
        if g.get("fim"):
            m = re.search(g["fim"], cru[ini:], re.S | re.I)
            if m:
                fim = ini + m.start()
        k = 0
        for m in re.finditer(g["padrao"], cru[ini:fim], re.S | re.M):
            k += 1
            gd = m.groupdict()
            num = (gd.get("numero") or str(k)).strip()
            enun = re.sub(r"\s+", " ", gd.get("enunciado") or "").strip()
            if not enun:
                continue
            itens.append({"id": f"{g.get('prefixo', g['nivel'])}{num}", "nivel": g["nivel"], "numero": num,
                          "rotulo": (gd.get("rotulo") or "").strip() or None, "enunciado": enun,
                          "pai": None, "pai_nivel": g.get("pai_nivel"), "fonte": g["fonte"],
                          "origem": "regra"})
    return itens


def urn_lexml(ato):
    """A URN do LexML de um ato federal (lei, lei complementar, decreto), ou None.

    `ato.urn_lexml`, quando curada no registro, vale sobre a montada (ato composto, como o do
    Plansab, que é decreto e portaria interministerial).

    Só se monta a URN de norma federal numerada, com data e número; portaria e resolução de
    ministério ou conselho não têm autoridade federal genérica no LexML e ficam sem URN, em vez
    de ganhar uma inventada."""
    if ato and ato.get("urn_lexml"):                 # curada no registro: vale sobre a montada
        return ato["urn_lexml"]
    if not ato or not ato.get("data") or not ato.get("numero"):
        return None
    tipo = TIPOS_LEXML.get((ato.get("tipo") or "").strip().lower())
    num = re.sub(r"\D", "", str(ato["numero"]))
    if not tipo or not num or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", ato["data"]):
        return None
    return f"urn:lex:br:federal:{tipo}:{ato['data']};{num}"


def confere_lexml(urn):
    """Metadados da norma na API do normas.leg.br, ou None se a URN não resolve."""
    b, _, _ = baixa(NORMAS_API + urn)
    d = json.loads(b.decode("utf-8"))
    if d.get("legislationIdentifier") != urn:
        return None
    return {"urn": urn, "lexml": LEXML_URN + urn, "titulo": d.get("headline") or d.get("name"),
            "ementa": d.get("abstract"), "publicacao": d.get("datePublished"),
            "conferido_em": datetime.date.today().isoformat()}


def le_lexml():
    if not os.path.exists(LEXML):
        return {}
    with open(LEXML, encoding="utf-8") as fh:
        return json.load(fh).get("atos", {})


def extrai(r):
    fontes, sem_texto = {}, []
    for f in r.get("fontes", []):
        meta, texto = le_texto(r["sigla"], f["id"])
        if texto is None:
            sem_texto.append(f["id"])
        else:
            fontes[f["id"]] = Fonte(meta, texto)
    brutos = [dict(i, origem="transcricao") for i in r.get("itens", [])] + aplica_regras(r, fontes)
    ok, falhos = [], []
    for i in brutos:
        f = fontes.get(i["fonte"])
        if f is None:
            falhos.append({"id": i["id"], "motivo": f"fonte {i['fonte']} sem texto colhido"})
            continue
        pos = f.acha(i["enunciado"])
        if pos < 0:
            falhos.append({"id": i["id"], "motivo": "não aparece literalmente na fonte",
                           "enunciado": i["enunciado"], "mais_parecido": f.parecido(i["enunciado"])})
            continue
        ok.append(dict(i, _pos=pos, pagina=i.get("pagina") or f.pagina(pos)))
    # pai por posição: o item de nível pai_nivel mais próximo antes, na mesma fonte
    for i in ok:
        if not i.get("pai") and i.get("pai_nivel"):
            cand = [j for j in ok if j["nivel"] == i["pai_nivel"] and j["fonte"] == i["fonte"]
                    and j["_pos"] <= i["_pos"]]
            if cand:
                i["pai"] = max(cand, key=lambda j: j["_pos"])["id"]
    ids = {i["id"] for i in ok}
    for i in ok:                     # pai que não passou na verificação: o filho fica, sem pai
        if i.get("pai") and i["pai"] not in ids:
            i["pai_nao_verificado"] = i.pop("pai")
    sigla = r["sigla"]
    itens = [{"id": f"{sigla}.{i['id']}", "nivel": i["nivel"], "numero": i.get("numero"),
              "rotulo": i.get("rotulo"), "enunciado": i["enunciado"],
              "pai": f"{sigla}.{i['pai']}" if i.get("pai") else None,
              "fonte": i["fonte"], "pagina": i.get("pagina"), "origem": i["origem"]}
             for i in ok]
    niveis = {}
    for i in itens:
        niveis[i["nivel"]] = niveis.get(i["nivel"], 0) + 1
    meta_f = []
    for f in r.get("fontes", []):
        m = fontes[f["id"]].meta if f["id"] in fontes else {}
        meta_f.append({"id": f["id"], "url": f["url"], "titulo": f.get("titulo"), "editor": f.get("editor"),
                       "ano": f.get("ano"), "primaria": f.get("primaria", True),
                       "formato": m.get("formato"), "sha256": m.get("sha256"), "bytes": m.get("bytes"),
                       "paginas": m.get("paginas"), "coletado_em": m.get("coletado_em"),
                       "colhida": f["id"] in fontes})
    declarados = len(brutos)
    situacao = ("sem_fonte" if not fontes else "sem_itens" if not itens
                else "completa" if not falhos and r.get("estrutura_completa", False) else "parcial")
    return {
        "sigla": sigla, "nome": r["nome"], "tipo": r.get("tipo"), "camada": r["camada"],
        "natureza": r.get("natureza"),
        "situacao": r["situacao"], "orgao": r.get("orgao"),
        "ato": dict(r["ato"], lexml=le_lexml().get(r["sigla"])) if r.get("ato") else None,
        "horizonte": r.get("horizonte"), "niveis_declarados": r.get("niveis"),
        "estrutura_completa": r.get("estrutura_completa", False), "notas": r.get("notas"),
        "fontes": meta_f, "fontes_sem_texto": sem_texto,
        "situacao_coleta": situacao, "itens_declarados": declarados,
        "itens_verificados": len(itens), "por_nivel": niveis,
        "itens": itens, "nao_verificados": falhos,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--colhe", nargs="*", metavar="SIGLA")
    ap.add_argument("--refaz", action="store_true")
    ap.add_argument("--verifica", metavar="SIGLA")
    ap.add_argument("--texto", nargs="+", metavar="SIGLA")
    ap.add_argument("--pagina", type=int)
    ap.add_argument("--busca")
    ap.add_argument("--lexml", action="store_true",
                    help="rede: confere no LexML (via normas.leg.br) o ato de cada instrumento")
    a = ap.parse_args(argv)

    if a.texto:
        sigla = a.texto[0]
        r = registros([sigla]).get(sigla)
        fid = a.texto[1] if len(a.texto) > 1 else (r["fontes"][0]["id"] if r else "f1")
        meta, texto = le_texto(sigla, fid)
        if texto is None:
            sys.exit(f"sem texto colhido para {sigla}/{fid}")
        if a.busca:
            for k, pag in enumerate(texto.split("\f"), 1):
                for m in re.finditer(a.busca, pag, re.I):
                    ini = max(0, m.start() - 160)
                    print(f"--- p. {k}: …{pag[ini:m.end() + 300]}…")
        elif a.pagina:
            print(texto.split("\f")[a.pagina - 1])
        else:
            print(json.dumps(meta, ensure_ascii=False))
            print(texto)
        return

    if a.lexml:
        atos, sem = {}, {}
        for sigla, r in registros().items():
            urn = urn_lexml(r.get("ato"))
            if not urn:
                sem[sigla] = (r.get("ato") or {}).get("tipo") or "sem ato registrado"
                continue
            try:
                x = confere_lexml(urn)
            except Exception as e:  # noqa: BLE001 — registra e segue
                x, sem[sigla] = None, f"falhou: {type(e).__name__}"
            if x:
                atos[sigla] = x
            else:
                sem.setdefault(sigla, f"URN não resolve: {urn}")
            print(f"{sigla}: {'ok ' + x['titulo'] if x else sem[sigla]}")
            time.sleep(PAUSA)
        with open(LEXML, "w", encoding="utf-8", newline="\n") as fh:
            json.dump({"_doc": ("Ato que institui cada instrumento, na referência oficial do LexML "
                                "(URN), conferido na API pública do normas.leg.br. 'fora_do_lexml' "
                                "diz por que um instrumento não tem URN: portaria e resolução de "
                                "ministério ou conselho, ou ato não registrado. METODO §55."),
                       "atos": atos, "fora_do_lexml": sem}, fh, ensure_ascii=False, indent=1, sort_keys=True)
        print(f"{len(atos)} atos conferidos no LexML; {len(sem)} fora → {LEXML}")
        return

    if a.colhe is not None:
        regs = registros(a.colhe or None)
        falhas = 0
        for sigla, r in regs.items():
            for f in r.get("fontes", []):
                try:
                    print(f"{sigla}/{f['id']}: {colhe_fonte(sigla, f, a.refaz)}")
                except Exception as e:  # noqa: BLE001 — registra e segue
                    falhas += 1
                    print(f"{sigla}/{f['id']}: FALHOU — {type(e).__name__}: {e}  ({f['url']})")
                time.sleep(PAUSA)
        print(f"{len(regs)} instrumentos; {falhas} fontes falharam")
        return

    if a.verifica:
        r = registros([a.verifica]).get(a.verifica)
        if not r:
            sys.exit(f"sem registro para {a.verifica}")
        for e in valida_registro(r):
            print("REGISTRO:", e)
        x = extrai(r)
        print(f"{x['sigla']}: {x['itens_verificados']} de {x['itens_declarados']} itens verificados; "
              f"por nível {x['por_nivel']}; coleta {x['situacao_coleta']}")
        for f in x["nao_verificados"]:
            print(f"  ✗ {f['id']}: {f['motivo']}")
            if f.get("mais_parecido"):
                print(f"      transcrito: {normaliza(f['enunciado'])[:160]}")
                print(f"      na fonte  : {f['mais_parecido']['trecho'][:160] if f['mais_parecido']['trecho'] else '-'}"
                      f"  (semelhança {f['mais_parecido']['razao']})")
        return

    regs = registros()
    out, erros = {}, {}
    for sigla, r in regs.items():
        e = valida_registro(r)
        if e:
            erros[sigla] = e
            continue
        out[sigla] = extrai(r)
    gov = [x for x in out.values() if x["camada"] == "governo"]
    resumo = {
        "instrumentos": len(out), "instrumentos_de_governo": len(gov),
        "itens_verificados": sum(x["itens_verificados"] for x in out.values()),
        "itens_nao_verificados": sum(len(x["nao_verificados"]) for x in out.values()),
        "por_situacao_de_coleta": {s: sorted(k for k, x in out.items() if x["situacao_coleta"] == s)
                                   for s in ("completa", "parcial", "sem_itens", "sem_fonte")},
        "registros_com_erro": erros,
    }
    doc = ("Instrumentos de planejamento colhidos na fonte oficial (src/planos.py). Cada item foi "
           "conferido literalmente contra o texto da sua fonte; o que não confere fica em "
           "nao_verificados e não entra em análise. Registro curado em data/planos/registro/.")
    with open(SAIDA, "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"_doc": doc, "resumo": resumo, "instrumentos": out}, fh, ensure_ascii=False, indent=1,
                  sort_keys=True)
    print(f"{resumo['instrumentos']} instrumentos · {resumo['itens_verificados']} itens verificados · "
          f"{resumo['itens_nao_verificados']} não verificados · registros com erro: {len(erros)}")
    for s, v in resumo["por_situacao_de_coleta"].items():
        if v:
            print(f"  {s}: {', '.join(v)}")
    print(f"→ {SAIDA}")


if __name__ == "__main__":
    main()
