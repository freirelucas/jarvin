"""Mapa temático: o que cada item de plano e cada obra do Ipea tratam, com a evidência.

Substitui o déficit planejamento → Ipea (decisão do responsável de 2026-10-13, METODO §38). O
mapa não compara camadas: não há fatia, razão nem "falta". Diz só "este item trata deste tema,
e aqui está o trecho que casou".

- **Temas:** `data/mapa_temas.json` (termos com \\b; siglas com caixa no texto cru).
- **Planos:** itens dos instrumentos de governo vigentes (`planos_itens.json`), só o enunciado
  verificado, sem títulos de capítulo, indicadores, atos de aprovação, marcadores vazios e
  repetidos.
- **Ipea:** obras desde 2010, só pelo **catálogo** da obra (palavras-chave e classificação),
  não pelo resumo. A régua de 13/10 errava no resumo, que cita assuntos de passagem
  (docs/REGUA_V3.md no ramo da régua).
- **Termo largo** (casa mais de 10% dos documentos de uma camada) não liga sozinho: só com
  outro termo do mesmo tema.
- **Validação.** Um tema só aparece numa camada se passou na precisão dessa camada:
  - amostra de até N_VALIDA vínculos por tema e camada, sorteada com semente fixa;
  - dois codificadores cegos; o vínculo é correto se os dois disserem sim;
  - limiar PRECISAO_MINIMA, com pelo menos N_MINIMO casos.
  Os limiares estão fixados aqui antes da codificação.

Uso:
  python src/mapa_tematico.py --amostra    # sorteia a amostra de validação
  python src/mapa_tematico.py              # monta o mapa com a validação que houver
Só stdlib.
"""
import collections
import json
import os
import random
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import load_items, norm, year_of  # noqa: E402
from preditivo import TETO_GENERICO  # noqa: E402

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(RAIZ, "data")
TEMAS = os.path.join(DATA, "mapa_temas.json")
AMOSTRA = os.path.join(DATA, "mapa_amostra.json")
CODIFICADORES = [os.path.join(DATA, f"mapa_codificador_{c}.json") for c in ("A", "B")]
# Terceiro codificador, de outro modelo (decisão do responsável, 19/10): recodifica às cegas as
# mesmas amostras (docs/codificacao_externa/LEIA.md). Regra fixada aqui ANTES da codificação:
# com três, o vínculo é correto quando a maioria (2 de 3) diz sim; o resultado só dos dois
# primeiros fica publicado ao lado, e a concordância entre modelos também.
CODIFICADOR_EXTERNO = os.path.join(DATA, "mapa_codificador_C.json")
SAIDA = os.path.join(DATA, "mapa_tematico.json")
# o tema de cada obra do Ipea, só nos temas validados do lado Ipea: é a régua dos temas da P1
# desde 19/10 (decisão do responsável: os doze saem, entram os do mapa). Dona da definição.
OBRA_TEMA = os.path.join(DATA, "mapa_obra_tema.json")
APP = os.path.join(RAIZ, "site", "dados", "app", "mapa.json")
DESDE = 2010
SEMENTE = 20261013
N_VALIDA = 20
N_MINIMO = 10
PRECISAO_MINIMA = 0.85
NIVEIS_FORA = {"capitulo", "indicador", "indice_chave", "aprovacao"}
MARCADORES_FORA = re.compile(r"^\s*(em definicao|a definir|nao se aplica)\s*[.;]?\s*$")
CAMADAS = ("planos", "ipea")

# ── os três eixos como lente do mapa (decisão do responsável, 2026-10-13: opção 2) ──────────
# A tríade é a da cúspide (data/cuspide_eixos.json): tecnologia (o fazer e o saber), ecologia
# (terra), demografia (homem). Cada tema recebe um pólo pela regra abaixo, fixada antes da
# codificação: dois codificadores cegos dão a cada tema um pólo principal e, se couber, um
# secundário, vendo nome, definição e exemplos reais de vínculos.
#   - os dois dão o mesmo principal                       → o tema fica nesse pólo;
#   - os dois dão o mesmo par {principal, secundário}       → o tema fica entre esses dois pólos;
#   - qualquer outra combinação                            → "sem pólo definido" (mostrado assim).
# Precisão declarada em 13/10, depois da codificação e sem mudar classificação alguma: quando os
# dois dizem "nenhum", é concordância, não divergência; o tema aparece como "fora da tríade".
EIXOS_AMOSTRA = os.path.join(DATA, "mapa_eixos_amostra.json")
EIXOS_COD = [os.path.join(DATA, f"mapa_eixos_codificador_{c}.json") for c in ("A", "B")]
EIXOS_COD_EXTERNO = os.path.join(DATA, "mapa_eixos_codificador_C.json")
EXEMPLOS_POR_TEMA = 6


def carrega_temas():
    with open(TEMAS, encoding="utf-8") as f:
        R = json.load(f)
    termos = []          # (tema, rótulo, regex, sigla?)
    for t in R["temas"]:
        for k in t["termos"]:
            termos.append((t["id"], k, re.compile(r"\b(?:" + k + r")\b"), False))
        for k in t.get("siglas", []):
            termos.append((t["id"], k, re.compile(r"\b(?:" + k + r")\b"), True))
    return R, termos


def documentos():
    """Itens de plano e obras do Ipea, cada um com o texto cru e o normalizado."""
    with open(os.path.join(DATA, "planos_itens.json"), encoding="utf-8") as f:
        P = json.load(f)
    docs = []
    for sg, x in sorted(P["instrumentos"].items()):
        if x["camada"] != "governo" or x["situacao"] != "vigente":
            continue
        vistos = set()
        for i in x["itens"]:
            t = norm(i["enunciado"])
            if i["nivel"] in NIVEIS_FORA or MARCADORES_FORA.match(t) or t in vistos:
                continue
            vistos.add(t)
            docs.append({"camada": "planos", "id": i["id"], "instrumento": sg, "nivel": i["nivel"],
                         "pagina": i.get("pagina"), "cru": i["enunciado"], "texto": t})
    for it in load_items():
        ano = year_of(it)
        if (ano or 0) < DESDE:
            continue
        cat = list(dict.fromkeys(it.get("keywords", []) + it.get("classification", [])))
        if not cat:
            continue
        cru = " | ".join(cat)
        docs.append({"camada": "ipea", "id": it["uuid"], "ano": ano,
                     "titulo": " ".join(it.get("title", [])), "uri": (it.get("uri") or [None])[0],
                     "cru": cru, "texto": norm(cru)})
    return docs, P


def vinculos(docs, termos):
    """doc → {tema: [termos que casaram]}, com a regra do termo largo por camada."""
    casa = [[] for _ in termos]
    for n, d in enumerate(docs):
        for k, (_, _, rx, sigla) in enumerate(termos):
            if rx.search(d["cru"] if sigla else d["texto"]):
                casa[k].append(n)
    tam = collections.Counter(d["camada"] for d in docs)
    largos = set()
    for k, ns in enumerate(casa):
        por = collections.Counter(docs[n]["camada"] for n in ns)
        if any(por[c] / tam[c] > TETO_GENERICO for c in por):
            largos.add(k)
    por_doc = collections.defaultdict(lambda: collections.defaultdict(list))
    for k, ns in enumerate(casa):
        for n in ns:
            por_doc[n][termos[k][0]].append(k)
    out = {}
    for n, temas in por_doc.items():
        v = {t: ks for t, ks in temas.items() if any(k not in largos for k in ks) or len(ks) >= 2}
        if v:
            out[n] = v
    return out, largos


def normaliza_com_posicoes(cru):
    """O texto de common.norm e, para cada caractere dele, a posição no texto cru. Serve para
    destacar no original o trecho que casou no normalizado."""
    sai, pos, espaco = [], [], False
    for i, ch in enumerate(cru):
        base = "".join(c for c in unicodedata.normalize("NFKD", ch) if not unicodedata.combining(c)).lower()
        for c in base:
            if c.isspace():
                if sai and not espaco:
                    sai.append(" ")
                    pos.append(i)
                espaco = True
            else:
                sai.append(c)
                pos.append(i)
                espaco = False
    while sai and sai[-1] == " ":
        sai.pop()
        pos.pop()
    return "".join(sai), pos


def trecho(d, termos, ks, raio=70):
    """O trecho do texto cru em volta do primeiro termo que casou, com o termo entre ⟦ ⟧."""
    cru = d["cru"]
    alvo, pos = normaliza_com_posicoes(cru)
    for k in ks:
        _, _, rx, sigla = termos[k]
        m = rx.search(cru if sigla else alvo)
        if m:
            a, b = (m.start(), m.end()) if sigla else (pos[m.start()], pos[m.end() - 1] + 1)
            break
    else:
        return cru[:2 * raio]
    i, j = max(0, a - raio), min(len(cru), b + raio)
    return ("…" if i else "") + cru[i:a] + "⟦" + cru[a:b] + "⟧" + cru[b:j] + ("…" if j < len(cru) else "")


def sorteia_amostra(docs, termos, vinc, R):
    temas = {t["id"]: t for t in R["temas"]}
    rng = random.Random(SEMENTE)
    por = collections.defaultdict(list)
    for n, v in vinc.items():
        for t in v:
            por[(docs[n]["camada"], t)].append(n)
    casos = []
    for (c, t) in sorted(por):
        for k, n in enumerate(rng.sample(sorted(por[(c, t)]), min(N_VALIDA, len(por[(c, t)])))):
            d = docs[n]
            texto = d["cru"] if c == "planos" else f"{d['titulo']} | catálogo: {d['cru']}"
            casos.append({"caso": f"{c[0]}{t:02d}-{k:02d}", "camada": c, "tema_id": t, "id": d["id"],
                          "texto": texto[:1200], "tema": temas[t]["nome"],
                          "definicao": temas[t]["definicao"]})
    with open(AMOSTRA, "w", encoding="utf-8", newline="\n") as f:
        json.dump(casos, f, ensure_ascii=False, indent=1)
    print(f"{len(casos)} casos → {AMOSTRA}")


def _le(p):
    with open(p, encoding="utf-8") as f:
        return {k: v for k, v in json.load(f).items() if not k.startswith("_")}


def kappa(x, y, casos):
    po = sum(x[k] == y[k] for k in casos) / len(casos)
    pa = sum(x[k] == "sim" for k in casos) / len(casos)
    pb = sum(y[k] == "sim" for k in casos) / len(casos)
    pe = pa * pb + (1 - pa) * (1 - pb)
    return {"casos": len(casos), "concordancia": round(po, 3),
            "kappa": round((po - pe) / (1 - pe), 3) if pe < 1 else None}


def validacao():
    """{(camada, tema): {...}} a partir da amostra e dos codificadores, se existirem. Com dois,
    o vínculo é correto quando os dois dizem sim; com o terceiro (outro modelo), quando a
    maioria diz sim (2 de 3). Nos dois casos, "a maioria" = pelo menos 2."""
    if not (os.path.exists(AMOSTRA) and all(os.path.exists(p) for p in CODIFICADORES)):
        return {}, None
    with open(AMOSTRA, encoding="utf-8") as f:
        A = json.load(f)
    J = [_le(p) for p in CODIFICADORES]
    externo = os.path.exists(CODIFICADOR_EXTERNO)
    if externo:
        J.append(_le(CODIFICADOR_EXTERNO))
    assert all(set(j) == {x["caso"] for x in A} for j in J), "codificação incompleta"
    por = collections.defaultdict(list)
    for x in A:
        por[(x["camada"], x["tema_id"])].append(x["caso"])
    out = {}
    for (c, t), cs in por.items():
        ok = sum(1 for k in cs if sum(j[k] == "sim" for j in J) >= 2)
        prec = ok / len(cs)
        out[(c, t)] = {"n": len(cs), "corretos": ok, "precisao": round(prec, 3),
                       "validado": len(cs) >= N_MINIMO and prec >= PRECISAO_MINIMA}
        if externo:
            dois = sum(1 for k in cs if J[0][k] == J[1][k] == "sim") / len(cs)
            out[(c, t)]["precisao_so_A_e_B"] = round(dois, 3)
    concordancia = {}
    for c in CAMADAS:
        cs = [x["caso"] for x in A if x["camada"] == c]
        concordancia[c] = kappa(J[0], J[1], cs)
        if externo:
            concordancia[c]["A_x_externo"] = kappa(J[0], J[2], cs)
            concordancia[c]["B_x_externo"] = kappa(J[1], J[2], cs)
    return out, concordancia


def polos():
    """Os três pólos, lidos da cúspide (dona da definição dos eixos)."""
    with open(os.path.join(DATA, "cuspide_eixos.json"), encoding="utf-8") as f:
        C = json.load(f)["eixos"]
    return {k: {"rotulo": v["rotulo"], "termos": [t.strip('"') for t in v["termos"]]} for k, v in C.items()}


def sorteia_amostra_eixos(docs, vinc, R, val):
    """Exemplos só do lado em que o tema passou na validação: vínculo não validado pode ser erro e
    induziria o codificador. Tema sem lado validado vai só com nome e definição."""
    rng = random.Random(SEMENTE + 7)
    out = []
    for t in R["temas"]:
        ex = []
        for c in CAMADAS:
            if not val.get((c, t["id"]), {}).get("validado"):
                continue
            ns = sorted(n for n, v in vinc.items() if docs[n]["camada"] == c and t["id"] in v)
            for n in rng.sample(ns, min(EXEMPLOS_POR_TEMA // 2, len(ns))):
                d = docs[n]
                ex.append(d["cru"][:300] if c == "planos" else f"{d['titulo'][:200]} (obra do Ipea)")
        out.append({"tema_id": t["id"], "tema": t["nome"], "definicao": t["definicao"], "exemplos": ex})
    with open(EIXOS_AMOSTRA, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"polos": polos(), "temas": out}, f, ensure_ascii=False, indent=1)
    print(f"{len(out)} temas → {EIXOS_AMOSTRA}")


def polo_dos_temas():
    """{tema_id: {...}} pela regra fixada acima, generalizada por maioria (pelo menos 2):
    a maioria dá o mesmo principal → o pólo; a maioria diz "nenhum" → fora da tríade; a maioria
    dá o mesmo par → entre os dois; senão, sem pólo definido. Com dois codificadores, maioria =
    os dois (a regra de 13/10, sem mudança)."""
    if not all(os.path.exists(p) for p in EIXOS_COD):
        return {}, None
    J = [_le(p) for p in EIXOS_COD]
    if os.path.exists(EIXOS_COD_EXTERNO):
        J.append(_le(EIXOS_COD_EXTERNO))
    ids = set.intersection(*(set(j) for j in J))
    out, iguais = {}, 0
    for k in ids:
        cods = [j[k] for j in J]
        principal = collections.Counter(c["principal"] for c in cods).most_common(1)[0]
        pares = collections.Counter(frozenset({c["principal"], c.get("secundario")} - {None, "nenhum"})
                                    for c in cods).most_common(1)[0]
        iguais += principal[1] == len(J)
        if principal[1] >= 2 and principal[0] != "nenhum":
            out[int(k)] = {"polo": principal[0], "entre": None}
        elif pares[1] >= 2 and len(pares[0]) == 2:
            out[int(k)] = {"polo": None, "entre": sorted(pares[0])}
        else:
            out[int(k)] = {"polo": None, "entre": None}
        if principal[1] >= 2 and principal[0] == "nenhum":
            out[int(k)]["fora_da_triade"] = True
        out[int(k)]["codificadores"] = cods
    return out, {"temas": len(ids), "codificadores": len(J), "mesmo_polo_principal": iguais}



def _ato(a):
    """O ato do instrumento como o sítio mostra: tipo, número, data e a referência LexML."""
    if not a:
        return None
    lx = a.get("lexml") or {}
    return {"tipo": a.get("tipo"), "numero": a.get("numero"), "data": a.get("data"),
            "titulo": lx.get("titulo"), "lexml": lx.get("lexml"), "ementa": lx.get("ementa")}

def main():
    R, termos = carrega_temas()
    docs, P = documentos()
    vinc, largos = vinculos(docs, termos)
    if "--amostra-eixos" in sys.argv:
        if any(os.path.exists(p) for p in EIXOS_COD):
            sys.exit("a codificação dos eixos já existe: sortear de novo invalidaria a regra")
        sorteia_amostra_eixos(docs, vinc, R, validacao()[0])
        return
    if "--amostra" in sys.argv:
        if any(os.path.exists(p) for p in CODIFICADORES):
            sys.exit("a codificação já existe: sortear de novo invalidaria a validação")
        sorteia_amostra(docs, termos, vinc, R)
        return
    val, conc = validacao()
    pol, conc_eixos = polo_dos_temas()
    nomes = {s: x["nome"] for s, x in P["instrumentos"].items()}
    temas_out = []
    for t in R["temas"]:
        ent = {"id": t["id"], "nome": t["nome"], "definicao": t["definicao"],
               "eixo": {k: v for k, v in pol.get(t["id"], {}).items() if k != "codificadores"} or None}
        for c in CAMADAS:
            v = val.get((c, t["id"]), {"n": 0, "corretos": 0, "precisao": None, "validado": False})
            ns = sorted((n for n, x in vinc.items() if docs[n]["camada"] == c and t["id"] in x),
                        key=lambda n: (docs[n].get("instrumento", ""), -(docs[n].get("ano") or 0), docs[n]["id"]))
            bloco = {"validacao": v, "vinculos": len(ns)}
            if v["validado"]:
                if c == "planos":
                    bloco["itens"] = [{"id": docs[n]["id"], "instrumento": docs[n]["instrumento"],
                                       "nivel": docs[n]["nivel"], "pagina": docs[n]["pagina"],
                                       "trecho": trecho(docs[n], termos, vinc[n][t["id"]])} for n in ns]
                else:
                    bloco["obras"] = [{"id": docs[n]["id"], "ano": docs[n]["ano"], "titulo": docs[n]["titulo"][:200],
                                       "uri": docs[n]["uri"],
                                       "catalogo": trecho(docs[n], termos, vinc[n][t["id"]], raio=50)} for n in ns]
            ent[c] = bloco
        temas_out.append(ent)
    # coocorrência (coword) entre temas validados, por lado: quantos documentos ligam os dois
    valid = {c: {t["id"] for t in temas_out if t[c]["validacao"]["validado"]} for c in CAMADAS}
    cooc = {}
    for c in CAMADAS:
        par, tam = collections.Counter(), collections.Counter()
        for n, v in vinc.items():
            if docs[n]["camada"] != c:
                continue
            ts = sorted(t for t in v if t in valid[c])
            for t in ts:
                tam[t] += 1
            for i in range(len(ts)):
                for j in range(i + 1, len(ts)):
                    par[(ts[i], ts[j])] += 1
        cooc[c] = [{"a": a, "b": b, "documentos": k,
                    "jaccard": round(k / (tam[a] + tam[b] - k), 4)}
                   for (a, b), k in sorted(par.items()) if k >= 3]
    obra_tema = {docs[n]["id"]: sorted(t for t in v if t in valid["ipea"])
                 for n, v in vinc.items() if docs[n]["camada"] == "ipea"}
    obra_tema = {u: ts for u, ts in sorted(obra_tema.items()) if ts}
    with open(OBRA_TEMA, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"_doc": ("Obra do Ipea (desde 2010, pelo catálogo) → temas do mapa validados no lado Ipea. "
                            "Régua dos temas da P1 desde 2026-10-19 (METODO §40)."),
                   "temas_validados": sorted(valid["ipea"]), "obras": obra_tema}, f, ensure_ascii=False, indent=0)
    total = collections.Counter(d["camada"] for d in docs)
    com = collections.Counter(docs[n]["camada"] for n in vinc)
    out = {
        "_doc": ("Mapa temático planos × Ipea (METODO §38). Liga documento a tema com o trecho que casou; não "
                 "compara camadas (sem fatia, razão ou déficit). Um tema aparece numa camada só se passou na "
                 "validação de precisão dessa camada; os demais levam só o número de vínculos não validados."),
        "parametros": {"desde": DESDE, "semente": SEMENTE, "amostra_por_tema_e_camada": N_VALIDA,
                       "minimo_de_casos": N_MINIMO, "precisao_minima": PRECISAO_MINIMA,
                       "teto_termo_largo": TETO_GENERICO, "niveis_fora": sorted(NIVEIS_FORA)},
        "documentos": dict(total), "documentos_com_algum_tema": dict(com),
        "termos_largos": sorted(termos[k][1] for k in largos),
        "concordancia_entre_codificadores": conc,
        "polos": polos(),
        "eixos_regra": ("dois codificadores cegos; mesmo pólo principal → o pólo; mesmo par → entre os dois; "
                        "senão, sem pólo definido"),
        "eixos_concordancia": conc_eixos,
        "instrumentos": {s: nomes[s] for s in sorted({d["instrumento"] for d in docs if d["camada"] == "planos"})},
        # o ato que institui cada instrumento; referência oficial no LexML quando há (METODO §55)
        "atos": {s: _ato(P["instrumentos"][s].get("ato"))
                 for s in sorted({d["instrumento"] for d in docs if d["camada"] == "planos"})},
        "temas": temas_out,
        "coocorrencia": {"_doc": ("Pares de temas validados no mesmo lado que aparecem juntos em pelo menos 3 "
                                  "documentos; Jaccard sobre os documentos de cada tema. Coocorrência não é "
                                  "relação causal nem adjacência: é o mesmo documento tratando dos dois."),
                         **cooc},
    }
    with open(SAIDA, "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    os.makedirs(os.path.dirname(APP), exist_ok=True)
    with open(APP, "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    val_n = sum(1 for t in temas_out for c in CAMADAS if t[c]["validacao"]["validado"])
    print(f"→ {SAIDA}: {len(temas_out)} temas, {val_n} pares tema×camada validados")


if __name__ == "__main__":
    main()
