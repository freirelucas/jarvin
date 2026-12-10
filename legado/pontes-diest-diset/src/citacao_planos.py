"""Citação dos planos de governo na bibliografia das obras do Ipea (só stdlib).

O mapa temático (METODO §38–§39) mostra o que os planos e as obras tratam, lado a lado, sem
comparar. Este módulo acrescenta uma ligação factual direta: **quais obras do Ipea citam cada
instrumento de governo na sua lista de referências**, com a referência literal de onde saiu.

- **Instrumentos:** os de governo vigentes em `data/planos_itens.json` (camada "governo",
  situação "vigente"). Os substituídos e os em elaboração não têm entrada própria; quando
  são edição anterior de um vigente (o PNE 2014-2024 do PNE de 2026), aparecem como edição.
- **Padrões:** `data/citacao_planos_padroes.json`, arquivo curado e contestável, com a regra
  escrita no `_doc`: nome oficial sem acento contra o texto dobrado; sigla com caixa e com
  contexto que desambigue; exclusões por instrumento; trecho dentro de endereço não conta.
- **Referências:** as extraídas do PDF de cada obra por `src/textos.py`
  (`data/textos.jsonl.gz`, campo `referencias`), só de obras com data de 2010 em diante
  (`common.year_of`, dc.date.issued). Cada citação leva a referência literal e o trecho que
  casou, recortado do texto cru pela posição (a dobra preserva o comprimento).
- **Edição:** a referência pode citar outra edição do instrumento. A ordem de decisão está em
  `edicao_da_referencia`; cada citação diz a edição, se é a vigente (sim, não ou
  indeterminada) e por qual regra se decidiu.
- **Texto corrido:** a extração do PDF às vezes cola parágrafos do corpo na última entrada da
  bibliografia. O trecho que cai depois de um cabeçalho de página ou no meio de uma oração
  longa sem pontuação bibliográfica é descartado e contado (`excluidas`).

Validação de precisão (regra fixada aqui antes de qualquer codificação):
  - amostra de até N_AMOSTRA referências distintas por instrumento com ao menos uma citação,
    sorteada com semente fixa por instrumento (`--amostra` grava `data/citacao_planos_amostra.json`
    com caso, referência literal e nome completo do instrumento; sem o trecho, para codificação cega);
  - dois codificadores cegos (`data/citacao_planos_codificador_A.json` e `_B.json`, caso → "sim"/"nao")
    respondem: "esta referência remete ao instrumento nomeado, em qualquer edição — o próprio
    documento, o ato que o institui, ou obra que o tem pelo nome — e não a outro de nome
    parecido (outro país, outra esfera de governo, outro programa)?" (a edição é registrada à
    parte, pela regra de edicao_da_referencia, e não entra na pergunta);
  - o caso é correto quando os dois dizem "sim"; se houver terceiro codificador (`_C.json`),
    vale a maioria;
  - instrumento validado se precisão ≥ PRECISAO_MINIMA com pelo menos N_MINIMO casos.
  Sem codificação, o instrumento sai como "não validado", com a contagem à vista.

Não há ranking de pessoas: a saída lista obras, não autores.

Uso:
  python src/citacao_planos.py             # → data/citacao_planos.json
  python src/citacao_planos.py --amostra   # sorteia a amostra de validação
"""
import collections
import gzip
import hashlib
import json
import os
import random
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import NOW_YEAR, load_items, year_of  # noqa: E402

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(RAIZ, "data")
PLANOS = os.path.join(DATA, "planos_itens.json")
PADROES = os.path.join(DATA, "citacao_planos_padroes.json")
TEXTOS = os.path.join(DATA, "textos.jsonl.gz")
SAIDA = os.path.join(DATA, "citacao_planos.json")
# o que o sítio mostra: totais de todos, e as obras só dos instrumentos validados
APP = os.path.join(RAIZ, "site", "dados", "app", "citacao.json")
AMOSTRA = os.path.join(DATA, "citacao_planos_amostra.json")
CODIFICADORES = [os.path.join(DATA, f"citacao_planos_codificador_{c}.json") for c in ("A", "B", "C")]

DESDE = 2010
SEMENTE = 20261019
N_AMOSTRA = 15
N_MINIMO = 5
PRECISAO_MINIMA = 0.90
MAX_PALAVRAS_ORACAO = 20     # oração sem pontuação bibliográfica mais longa que isto é texto corrido


# ───────────────────────── texto ─────────────────────────

_DOBRA = {}


def dobra(t):
    """Sem acento e em minúsculas, caractere a caractere: mesmo comprimento do original, para
    que a posição de um casamento no texto dobrado recorte o trecho literal no texto cru."""
    if t.isascii():
        return t.lower()
    out = []
    for c in t:
        d = _DOBRA.get(c)
        if d is None:
            d = _DOBRA[c] = unicodedata.normalize("NFKD", c)[0].lower()[0]
        out.append(d)
    return "".join(out)


RE_URL = re.compile(r"<[^>]*>|(?:https?:|www\.)\S+")


def em_endereco(cru, a, b):
    """O trecho [a, b) está dentro de um endereço eletrônico (URL, <...>, token com barra)?"""
    for m in RE_URL.finditer(cru):
        if m.start() <= a and b <= m.end():
            return True
    if " " in cru[a:b]:
        return False
    i = cru.rfind(" ", 0, a) + 1
    j = cru.find(" ", b)
    token = cru[i: j if j >= 0 else len(cru)]
    return bool(re.search(r"/|@|\.(gov|org|com|br)\b|https?|www\.", token))


# começo de outra referência colada na mesma entrada (autor em caixa alta ou travessão ABNT)
RE_INICIO_REF = re.compile(r"(?:(?<=[.>\]]\s)|(?<=[.>\]]))(?=_{2,}|—\.|[A-ZÀ-Ý][A-ZÀ-Ý'’\-]+"
                           r"(?:\s(?:DE|DA|DO|DOS|DAS|E|[A-ZÀ-Ý][A-ZÀ-Ý'’\-]+))*(?:,\s(?=[A-ZÀ-Ý])|\s[–-]\s|\.\s))")
# sinais de que o trecho está em texto do corpo ou em cabeçalho/rodapé colado na bibliografia
RE_PAGINA = re.compile(r"Texto para Discuss[ãa]o(?:\s\d){2,}|CAP[ÍI]TULO\s+\d|\b\d\s+Introdu[çc][ãa]o\b|"
                       r"\s\|(?:\s|$)|\d\s?\|\s|(?<![\d./-])\d{2,4}(?=[A-ZÀ-Ý][a-zà-ÿ]{2})")
# fim de frase: pontuação depois de palavra de 3+ caracteres (não corta em iniciais, "v.", "n.", "13.005")
RE_FIM_FRASE = re.compile(r"(?:(?<=[^\s.]{3})|(?<=\b[a-zà-ÿ]{2}))[.:?!](?=\s|$)|;|"
                          r"(?<=\b[A-ZÀ-Ý])\.(?=\s[A-ZÀ-Ý][a-zà-ÿ])")
RE_VERBO_DE_ATO = re.compile(r"^\s*(Institui|Aprova|Disp[õo]e|Estabelece|Regulamenta|Altera|Cria|Disciplina|"
                             r"Promulga|Define|Organiza|Atualiza|Revoga)\b")
RE_MARCA_PROSA = re.compile(r"\b(que|é|são|foi|foram|sendo|cujas?|cujos?|onde|pois|quando|nesse|neste|desse|"
                            r"deste|conforme|considera|configura|estabelece|previsto|prevista|deverá|visava|"
                            r"busca-se|destaca-se|analisamos|buscamos|propomos|apresentamos)\b")


def segmento(cru, a):
    """Os limites da referência que contém a posição a, dentro de uma entrada que pode trazer
    mais de uma colada."""
    ini, fim = 0, len(cru)
    for m in RE_INICIO_REF.finditer(cru):
        if m.start() <= a:
            ini = m.start()
        elif m.start() > a:
            fim = m.start()
            break
    return ini, fim


def _palavras(t):
    return re.findall(r"[A-Za-zÀ-ÿ]+", t)


def texto_corrido(cru, ini, a, b):
    """O trecho [a, b) parece texto do corpo, ou cabeçalho de página, colado na bibliografia?
    Devolve o motivo, ou None. Regras, nesta ordem:
      - sinal de página (cabeçalho do Texto para Discussão, "CAPÍTULO n", "n Introdução", barra
        vertical de cabeçalho, número de página colado à palavra) a até 150 caracteres do trecho;
      - oração antes do trecho (desde o último fim de frase) com mais de MAX_PALAVRAS_ORACAO
        palavras, salvo quando começa por verbo de ato normativo ("Institui", "Aprova"...);
      - frase que contém o trecho com 12+ palavras, vírgula e marca de prosa ("que", "foi",
        "nesse", "analisamos"...; só em minúsculas), salvo a mesma exceção."""
    janela = RE_SEM_ANO.sub(lambda m: " " * len(m.group(0)), cru[max(ini, a - 150): min(len(cru), b + 80)])
    if RE_PAGINA.search(janela):
        return "cabeçalho ou rodapé de página junto do trecho"
    antes = cru[ini:a]
    fins = list(RE_FIM_FRASE.finditer(antes))
    oracao = antes[fins[-1].end():] if fins else antes
    m = RE_FIM_FRASE.search(cru, b)
    resto = cru[b: m.start()] if m else cru[b:]
    if RE_VERBO_DE_ATO.match(oracao):
        return None
    if len(_palavras(oracao)) > MAX_PALAVRAS_ORACAO:
        return "oração longa sem pontuação bibliográfica antes do trecho"
    frase = oracao + cru[a:b] + resto
    if len(_palavras(frase)) >= 12 and "," in frase and RE_MARCA_PROSA.search(oracao + " " + resto):
        return "frase de texto corrido em volta do trecho"
    return None


RE_ANO = re.compile(r"(?<![\d.,/])(19\d\d|20\d\d)(?![\d.,]\d)")
RE_FAIXA = re.compile(r"\b(19\d\d|20\d\d)\s?(?:[-–/]|\ba\b)\s?(19\d\d|20\d\d)\b")
RE_SEM_ANO = re.compile(r"(?:Acess(?:o|ado) em|Retrieved|Citado em|cited|Accessed)[^.]{0,40}?\d{4}|"
                        r"<[^>]*>|(?:https?:|www\.)\S+")


def ano_citado(cru, ini, fim, a, b):
    """O ano da referência: o último ano do segmento fora de endereço e de data de acesso, fora
    do trecho casado, de faixas (horizonte, páginas) e de anos futuros. None se não há."""
    seg = RE_SEM_ANO.sub(lambda m: " " * len(m.group(0)), cru[ini:fim])
    fora = [(x.start() + ini, x.end() + ini) for x in RE_FAIXA.finditer(seg)] + [(a, b)]
    anos = [int(x.group(1)) for x in RE_ANO.finditer(seg)
            if not any(p <= x.start() + ini < q for p, q in fora) and int(x.group(1)) <= NOW_YEAR]
    return anos[-1] if anos else None


RE_HORIZ = re.compile(r"^[\s(:,–\-]{0,4}(?:\(?[A-Z][A-Z+\-]{1,10}\)?[\s(:,–\-]{0,4})?"
                      r"(?:para o per[íi]odo (?:de )?|ciclo |fase )?((?:19|20)\d\d)"
                      r"(?:\s?(?:[-–/]|a)\s?((?:19|20)\d\d))?(?!\d)")


def horizonte_apos(cru, b):
    """Horizonte escrito logo depois do nome ('PPA 2016-2019', 'PDE 2034'): (texto, é faixa)."""
    m = RE_HORIZ.match(cru[b: b + 40])
    if not m:
        return None
    return (f"{m.group(1)}-{m.group(2)}", True) if m.group(2) else (m.group(1), False)


# ───────────────────────── instrumentos e padrões ─────────────────────────

def instrumentos_vigentes():
    with open(PLANOS, encoding="utf-8") as f:
        P = json.load(f)["instrumentos"]
    return {sg: x for sg, x in sorted(P.items())
            if x.get("camada") == "governo" and x.get("situacao") == "vigente"}


def desde_vigente(x):
    """Ano de publicação da edição vigente: o menor entre início do horizonte, data do ato e
    ano da fonte primária (sobrescrito por 'vigente_desde' no arquivo de padrões)."""
    anos = [(x.get("horizonte") or {}).get("inicio")]
    d = (x.get("ato") or {}).get("data")
    anos.append(int(d[:4]) if d else None)
    anos += [f.get("ano") for f in x.get("fontes", []) if f.get("primaria")]
    anos = [a for a in anos if a]
    return min(anos) if anos else None


def carrega_padroes(vigentes=None):
    vigentes = vigentes if vigentes is not None else instrumentos_vigentes()
    with open(PADROES, encoding="utf-8") as f:
        R = json.load(f)["instrumentos"]
    falta = sorted(set(vigentes) - set(R))
    assert not falta, f"instrumento vigente sem padrão em {PADROES}: {falta}"
    out = {}
    for sg, x in vigentes.items():
        r = R[sg]
        c = lambda e: re.compile(e) if e else None  # noqa: E731
        out[sg] = {
            "nomes": [(n["re"], re.compile(r"\b(?:" + n["re"] + r")"), n.get("edicao")) for n in r["nomes"]],
            "siglas": [(s["re"], re.compile(s["re"]), c(s.get("contexto"))) for s in r.get("siglas", [])],
            "contexto": c(r.get("contexto")),
            "excluir": c(r.get("excluir")),
            "nome_com_ano": bool(r.get("nome_com_ano")),
            "pre_nome": re.compile("|".join(r"\b(?:" + n["re"] + ")" for n in r["nomes"])),
            "pre_sigla": re.compile("|".join("(?:" + s["re"] + ")" for s in r.get("siglas", [])))
                         if r.get("siglas") else None,
            "vigente": {"rotulo": f"vigente: {x['nome']}", "desde": r.get("vigente_desde") or desde_vigente(x),
                        "marcas": [re.compile(m) for m in r.get("marcas_vigente", [])],
                        "marcas_txt": r.get("marcas_vigente", [])},
            "edicoes": [{"rotulo": e["rotulo"], "desde": e["desde"], "registro": e.get("registro"),
                         "marcas": [re.compile(m) for m in e.get("marcas", [])]} for e in r.get("edicoes", [])],
        }
    return out


def acha(cru, autor, P, d=None):
    """O primeiro casamento válido do instrumento na referência: ("ok", a, b, padrão, edição
    fixa, início e fim do segmento), ("excluida", motivo) quando houve casamento mas ele não
    vale, ou None."""
    d = dobra(cru) if d is None else d
    if not (P["pre_nome"].search(d) or (P["pre_sigla"] and P["pre_sigla"].search(cru))):
        return None
    ctx = d + " | " + dobra(autor or "")
    if P["contexto"] and not P["contexto"].search(ctx):
        return None
    cands = []
    for txt, rx, ed in P["nomes"]:
        for m in rx.finditer(d):
            if m.end() > m.start():
                cands.append((m.start(), m.end(), txt, ed))
    for txt, rx, cx in P["siglas"]:
        if cx and not cx.search(ctx):
            continue
        for m in rx.finditer(cru):
            cands.append((m.start(), m.end(), txt, None))
    if not cands:
        return None
    if P["excluir"] and P["excluir"].search(ctx):
        return ("excluida", "padrão de exclusão do instrumento")
    motivo = None
    for a, b, txt, ed in sorted(cands, key=lambda c: (c[0], -c[1])):
        if em_endereco(cru, a, b):
            motivo = motivo or "trecho dentro de endereço eletrônico"
            continue
        ini, fim = segmento(cru, a)
        tc = texto_corrido(cru, ini, a, b)
        if tc:
            motivo = motivo or tc
            continue
        return ("ok", a, b, txt, ed, ini, fim)
    return ("excluida", motivo)


def edicao_da_referencia(cru, a, b, ini, fim, ed_fixa, P):
    """Qual edição a referência cita. Ordem de decisão:
      1. o padrão que casou só existe numa edição anterior (ed_fixa) → essa edição;
      2. horizonte escrito logo depois do nome (faixa "2016-2019", ou ano único quando o nome
         leva ano, como "PDE 2034") → a edição cujas marcas o reconhecem, senão "outra edição";
      3. marcas de edição (número do ato, horizonte) no segmento → a edição marcada, se uma só;
      4. ano da referência ≥ ano da edição vigente → vigente; senão a última edição listada
         publicada até aquele ano, ou "anterior à edição vigente";
      5. sem ano → indeterminada.
    Devolve (rótulo, vigente True/False/None, regra, ano citado)."""
    ano = ano_citado(cru, ini, fim, a, b)
    if ed_fixa:
        return ed_fixa, False, "nome próprio de edição anterior", ano
    seg = dobra(cru[ini:fim])
    V = P["vigente"]
    h = horizonte_apos(cru, b)
    if h and (h[1] or P["nome_com_ano"]):
        if any(m.search(h[0]) for m in V["marcas"]):
            return V["rotulo"], True, "horizonte escrito depois do nome", ano
        for e in P["edicoes"]:
            if any(m.search(h[0]) for m in e["marcas"]):
                return e["rotulo"], False, "horizonte escrito depois do nome", ano
        return f"outra edição (horizonte {h[0]})", False, "horizonte escrito depois do nome", ano
    marcadas = []
    if any(m.search(seg) for m in V["marcas"]):
        marcadas.append((V["rotulo"], True))
    for e in P["edicoes"]:
        if any(m.search(seg) for m in e["marcas"]):
            marcadas.append((e["rotulo"], False))
    if len(marcadas) == 1:
        return marcadas[0][0], marcadas[0][1], "marca de edição na referência", ano
    if len(marcadas) > 1:
        return "indeterminada (marcas de mais de uma edição)", None, "marcas conflitantes", ano
    if ano is None:
        return "indeterminada (referência sem ano)", None, "sem ano", None
    if V["desde"] and ano >= V["desde"]:
        return V["rotulo"], True, "ano da referência", ano
    antes = [e for e in P["edicoes"] if e["desde"] <= ano]
    if antes:
        return max(antes, key=lambda e: e["desde"])["rotulo"], False, "ano da referência", ano
    return "anterior à edição vigente (referência de ano anterior à sua publicação)", False, "ano da referência", ano


# ───────────────────────── leitura ─────────────────────────

def obras_desde(desde=DESDE):
    """uuid → metadados das obras do Repositório com data de `desde` em diante."""
    out = {}
    for it in load_items():
        a = year_of(it)
        if a is not None and a >= desde:
            out[it["uuid"]] = {"uuid": it["uuid"], "titulo": (it.get("title") or [""])[0], "ano": a,
                               "uri": (it.get("uri") or [None])[0], "tipo": (it.get("type") or [None])[0]}
    return out


def referencias_das_obras(obras):
    """(uuid, lista de referências) das obras pedidas, na ordem do arquivo de textos."""
    with gzip.open(TEXTOS, "rt", encoding="utf-8") as f:
        for linha in f:
            r = json.loads(linha)
            if r["uuid"] in obras and r.get("referencias"):
                yield r["uuid"], r["referencias"]


def bibliografia_id(refs):
    """Identificador da lista de referências: capítulos do mesmo livro herdam o PDF inteiro e
    trazem a mesma bibliografia (pares_href.coassinaram trata o mesmo caso)."""
    return hashlib.sha1("\n".join(x.get("texto") or "" for x in refs).encode()).hexdigest()[:12]


# ───────────────────────── validação ─────────────────────────

def sorteia_amostra(D):
    """Até N_AMOSTRA referências distintas por instrumento com citação, semente fixa por
    instrumento (acrescentar um instrumento não muda a amostra dos outros)."""
    casos = []
    for x in D["instrumentos"]:
        refs = sorted({c["referencia"] for o in x.get("obras", []) for c in o["citacoes"]})
        if not refs:
            continue
        rng = random.Random(f"{SEMENTE}:{x['sigla']}")
        for k, ref in enumerate(rng.sample(refs, min(N_AMOSTRA, len(refs)))):
            casos.append({"caso": f"{x['sigla']}-{k:02d}", "referencia": ref, "instrumento": x["nome"]})
    return casos


def validacao():
    """sigla → {n, corretos, precisao, validado} a partir da amostra e dos codificadores."""
    if not os.path.exists(AMOSTRA):
        return {}, "amostra não sorteada"
    with open(AMOSTRA, encoding="utf-8") as f:
        A = json.load(f)
    J = []
    for p in CODIFICADORES:
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                J.append(json.load(f))
    if len(J) < 2:
        return {}, "amostra sorteada; codificação pendente (dois codificadores cegos)"
    assert all(set(j) >= {x["caso"] for x in A} for j in J), "codificação incompleta"
    por = collections.defaultdict(list)
    for x in A:
        por[x["caso"].rsplit("-", 1)[0]].append(x["caso"])
    out = {}
    for sg, cs in por.items():
        if len(J) == 2:
            ok = sum(1 for k in cs if J[0][k] == J[1][k] == "sim")
        else:
            ok = sum(1 for k in cs if sum(j[k] == "sim" for j in J) * 2 > len(J))
        prec = ok / len(cs)
        out[sg] = {"n": len(cs), "corretos": ok, "precisao": round(prec, 3),
                   "validado": len(cs) >= N_MINIMO and prec >= PRECISAO_MINIMA}
    return out, f"{len(J)} codificadores"


# ───────────────────────── montagem ─────────────────────────

def monta(desde=DESDE):
    vig = instrumentos_vigentes()
    PP = carrega_padroes(vig)
    obras = obras_desde(desde)
    achados = collections.defaultdict(dict)              # sigla → uuid → [citações]
    excluidas = collections.defaultdict(collections.Counter)
    exemplos_excl = collections.defaultdict(list)
    bib = {}
    n_obras = n_refs = 0
    for uuid, refs in referencias_das_obras(obras):
        n_obras += 1
        n_refs += len(refs)
        bib[uuid] = bibliografia_id(refs)
        for i, x in enumerate(refs):
            cru = x.get("texto") or ""
            d = dobra(cru)
            for sg, P in PP.items():
                r = acha(cru, x.get("primeiro_autor"), P, d)
                if r is None:
                    continue
                if r[0] == "excluida":
                    excluidas[sg][r[1]] += 1
                    if len(exemplos_excl[sg]) < 3 and cru not in [e["referencia"] for e in exemplos_excl[sg]]:
                        exemplos_excl[sg].append({"motivo": r[1], "referencia": cru})
                    continue
                _, a, b, padrao, ed_fixa, ini, fim = r
                rot, vigente, regra, ano = edicao_da_referencia(cru, a, b, ini, fim, ed_fixa, P)
                achados[sg].setdefault(uuid, []).append({
                    "referencia": cru, "indice": i, "trecho": cru[a:b], "posicao": [a, b],
                    "padrao": padrao, "ano_citado": ano, "edicao": rot,
                    "edicao_vigente": vigente, "regra_da_edicao": regra})
    val, estado_val = validacao()
    saida = []
    for sg, x in vig.items():
        P = PP[sg]
        obs = []
        for uuid, cits in sorted(achados[sg].items(), key=lambda kv: (obras[kv[0]]["ano"], kv[0])):
            obs.append(dict(obras[uuid], bibliografia=bib[uuid], citacoes=cits))
        def conta(cond):
            return sum(1 for o in obs if any(cond(c) for c in o["citacoes"]))
        v = val.get(sg)
        saida.append({
            "sigla": sg, "nome": x["nome"], "orgao": x.get("orgao"), "ato": x.get("ato"),
            "horizonte": x.get("horizonte"),
            "edicao_vigente": {"desde": P["vigente"]["desde"], "marcas": P["vigente"]["marcas_txt"]},
            "totais": {
                "obras": len(obs),
                "bibliografias_distintas": len({o["bibliografia"] for o in obs}),
                "referencias": sum(len(o["citacoes"]) for o in obs),
                "obras_que_citam_a_edicao_vigente": conta(lambda c: c["edicao_vigente"] is True),
                "obras_que_citam_edicao_anterior": conta(lambda c: c["edicao_vigente"] is False),
                "obras_com_edicao_indeterminada": conta(lambda c: c["edicao_vigente"] is None),
                "referencias_excluidas": sum(excluidas[sg].values()),
            },
            "validacao": v or {"n": 0, "corretos": 0, "precisao": None, "validado": False},
            "excluidas": {"por_motivo": dict(sorted(excluidas[sg].items())), "exemplos": exemplos_excl[sg]},
            "obras": obs,
        })
    com = [s for s in saida if s["totais"]["obras"]]
    return {
        "_doc": ("Obras do Ipea (desde %d) que citam na bibliografia cada instrumento de governo vigente "
                 "(data/planos_itens.json). Gerado por src/citacao_planos.py com os padrões curados de "
                 "data/citacao_planos_padroes.json sobre as referências extraídas dos PDFs (data/textos.jsonl.gz). "
                 "Cada citação traz a referência literal, o trecho que casou e a sua posição; a edição citada "
                 "é decidida pela regra de edicao_da_referencia. Ressalvas: a lista de referências vem da "
                 "extração automática do PDF (entrada truncada, colada a outra ou com texto do corpo); "
                 "capítulos de um mesmo livro herdam a bibliografia do PDF inteiro (ver "
                 "bibliografias_distintas); obra sem PDF ou sem seção de referências não entra. Nenhum "
                 "instrumento vale como validado sem a codificação cega da amostra. Lista obras, não "
                 "pessoas; não há ordenação por quantidade.") % desde,
        "parametros": {"desde": desde, "semente": SEMENTE, "amostra_por_instrumento": N_AMOSTRA,
                       "minimo_de_casos": N_MINIMO, "precisao_minima": PRECISAO_MINIMA,
                       "regra_do_caso": "correto quando os dois codificadores dizem sim; com três, a maioria",
                       "estado_da_validacao": estado_val},
        "resumo": {"instrumentos_considerados": len(saida), "instrumentos_com_citacao": len(com),
                   "obras_lidas": n_obras, "referencias_lidas": n_refs,
                   "obras_que_citam_algum_instrumento": len({o["uuid"] for s in saida for o in s["obras"]})},
        "instrumentos": saida,
    }


def _marca(c, raio=160):
    """A referência com o trecho que casou entre ⟦ ⟧, cortada em volta dele."""
    r, (a, b) = c["referencia"], c["posicao"]
    i, j = max(0, a - raio), min(len(r), b + raio)
    return ("…" if i else "") + r[i:a] + "⟦" + r[a:b] + "⟧" + r[b:j] + ("…" if j < len(r) else "")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if "--amostra" in argv:
        with open(SAIDA, encoding="utf-8") as f:
            D = json.load(f)
        casos = sorteia_amostra(D)
        with open(AMOSTRA, "w", encoding="utf-8", newline="\n") as f:
            json.dump(casos, f, ensure_ascii=False, indent=1)
        print(f"{len(casos)} casos → {AMOSTRA}")
        return 0
    D = monta()
    with open(SAIDA, "w", encoding="utf-8", newline="\n") as f:
        json.dump(D, f, ensure_ascii=False, indent=1)
    app = {"_doc": D["_doc"], "parametros": D["parametros"], "resumo": D["resumo"], "instrumentos": [
        {"sigla": x["sigla"], "nome": x["nome"], "totais": x["totais"], "validacao": x["validacao"],
         **({"obras": [{"titulo": o["titulo"], "ano": o["ano"], "uri": o["uri"],
                        "referencia": _marca(o["citacoes"][0]),
                        "vigente": o["citacoes"][0]["edicao_vigente"]}
                       for o in sorted(x["obras"], key=lambda o: (-(o["ano"] or 0), o["titulo"]))]}
            if x["validacao"]["validado"] else {})}
        for x in D["instrumentos"]]}
    with open(APP, "w", encoding="utf-8", newline="\n") as f:
        json.dump(app, f, ensure_ascii=False, separators=(",", ":"))
    print(json.dumps(D["resumo"], ensure_ascii=False))
    for s in D["instrumentos"]:
        t = s["totais"]
        print(f"  {s['sigla']:<15} obras {t['obras']:>4}  vigente {t['obras_que_citam_a_edicao_vigente']:>4}  "
              f"anterior {t['obras_que_citam_edicao_anterior']:>4}  indet. {t['obras_com_edicao_indeterminada']:>3}  "
              f"excluídas {t['referencias_excluidas']:>3}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
