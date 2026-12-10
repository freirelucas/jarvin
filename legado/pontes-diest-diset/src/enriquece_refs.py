"""Funde as referências extraídas dos PDFs do Ipea com o OpenAlex (D-fusao, 2026-10-05).

Por que existe
--------------
A ponte epistêmica do projeto — pessoas dos dois lados que leem a mesma literatura — era
medida de duas formas incompatíveis. `src/href.py` usava o OpenAlex: identificador exato,
mas só alcança quem tem perfil resolvido lá. `src/pares_href.py` usava as referências
extraídas dos PDFs do próprio Ipea: alcança muito mais gente, mas casa referência por chave
textual (`sobrenome|ano|4 palavras`), que separa variantes da mesma obra e não dá título
legível. A decisão do responsável foi **não escolher: fundir**.

Este módulo é a camada de enriquecimento que roda ANTES de qualquer análise. Ele pega a
referência como ela saiu do PDF e procura o registro canônico no OpenAlex, devolvendo
identificador, título, ano e DOI. Com isso:

- variantes textuais da mesma obra passam a ter o mesmo identificador (o travessão da ABNT,
  `______. Why nations fail`, deixa de virar uma obra à parte);
- a obra-ponte deixa de ser uma URL opaca e passa a ter título — que é o que transforma o
  achado em convite;
- fica medível quais referências são onipresentes, e portanto não dizem nada sobre leitura
  em comum (o Censo do IBGE não é ponte intelectual).

Ritmo
-----
Educado e retomável, por decisão do responsável. Toda busca passa pelo `net.py`, que tem
cache em disco, pausa entre chamadas (`NET_PAUSE`, padrão 0,4 s), retentativa com recuo
exponencial e o guarda `NET_OFFLINE`. O trabalho é ordenado por valor: primeiro as
referências citadas pelos DOIS lados, depois as mais citadas. `--orcamento` limita quantas
chamadas uma execução faz; a seguinte retoma de onde parou, porque o resolvido fica salvo e
o cache persiste. Rodar o módulo duas vezes não refaz busca nenhuma.

Como casa
---------
1. **Por DOI**, quando o texto da referência traz um. Exato, e em lote de 50 por chamada.
2. **Por título**, extraído do padrão ABNT (ver `titulo_abnt`). Aceita o candidato quando a
   semelhança de Jaccard entre os conjuntos de palavras passa de MIN_JACCARD **e** o ano bate
   com tolerância de TOL_ANO; ou quando a semelhança passa de JACCARD_SEGURO, aí sem exigir
   ano (edição diferente da mesma obra).

O que NÃO resolve fica registrado como não resolvido, com o motivo. Nunca se inventa
casamento: referência sem candidato bom continua valendo pela chave textual, que é o
comportamento de hoje.

Uso:  python src/enriquece_refs.py                  # orçamento padrão
      python src/enriquece_refs.py --orcamento 300  # limita as chamadas desta execução
      python src/enriquece_refs.py --so-relatar     # só lê o que já há e imprime a cobertura
"""
import argparse
import collections
import gzip
import json
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import net  # noqa: E402
import pares_href  # noqa: E402

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(RAIZ, "data")
TEXTOS = os.path.join(DATA, "textos.jsonl.gz")
SAIDA = os.path.join(DATA, "refs_canonicas.json")

MIN_OBRAS = 2          # referência citada por uma obra só não pode ser ponte
MIN_JACCARD = 0.60     # semelhança de título para aceitar com conferência de ano
JACCARD_SEGURO = 0.85  # semelhança que dispensa a conferência de ano (outra edição)
TOL_ANO = 1            # tolerância em anos
MIN_CRUZADO = 0.25     # semelhança mínima de título para aceitar um casamento por DOI
LOTE_DOI = 50          # DOIs por chamada
ORCAMENTO = 400        # chamadas por execução, se não vier outro

DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s,;)\]\"<]+)")
# A extração de texto do PDF insere espaço dentro do DOI: "10.1016/j. landusepol.2020.104913".
# Cortar no primeiro espaço devolve "10.1016/j", que é um prefixo de editora e o OpenAlex
# resolve para uma obra QUALQUER daquele acervo. Foi assim que nove referências distintas
# casaram todas com uma diretriz sobre morte súbita infantil. Remenda-se o espaço que vem
# logo depois de um ponto ou de uma barra, que é onde a quebra sempre cai.
REMENDA = re.compile(r"(?<=[./])\s+(?=[A-Za-z0-9])")
SUFIXO_CURTO = re.compile(r"^10\.\d{4,9}/[A-Za-z0-9]{0,3}$")


def extrai_doi(txt):
    """DOI da referência, remendando a quebra que a extração do PDF introduz.

    Devolve None quando o sufixo fica curto demais para ser um DOI de verdade — prefixo de
    editora sem artigo (`10.1016/j`) resolve para algo, e esse algo está errado.
    """
    m = DOI_RE.search(txt or "")
    if not m:
        return None
    resto = (txt or "")[m.start():]
    cand = REMENDA.sub("", resto)
    m2 = DOI_RE.match(cand)
    doi = (m2.group(1) if m2 else m.group(1)).rstrip(".,;)")
    return None if SUFIXO_CURTO.match(doi) else doi
MARCA = re.compile(r"(?:\b[A-ZÀ-Ý]\.|\bet\s+al\.|\((?:Org|Orgs|Ed|Eds|Coord|Comp)[a-z]*\.?\)\.?"
                   r"|_{2,}\.?|\bJR\.|\bJúnior\.|\bFilho\.)")
VEIC = re.compile(r"[.?]\s+(?:In:|Em:|\[S\.\s?l\.\]|Dispon|Rev\b|Revista\b|Journal\b|Brasília|Rio de|São Paulo"
                  r"|Belo Hori|Porto Ale|New York|Cambridge|London|Washington|Princeton|Oxford"
                  r"|Paris|Genev|Chicago|Boston|Texto para|Nota Téc|Discussion|Working|IPEA|Ipea"
                  r"|OECD|OCDE|World Bank|Elsevier|Springer|Routledge)")
INST = re.compile(r"^[A-ZÀ-Ý][A-ZÀ-Ý\s\.&/]{3,}(?:\s*[–\-—]\s*[A-ZÀ-Ýa-zà-ÿ\s\.]+?)?\.\s+(?=[A-ZÀ-Ý])")
NOME_EXT = re.compile(r"^[A-ZÀ-Ý][A-ZÀ-Ýa-zà-ÿ''\-]*(?:\s+(?:FILHO|JÚNIOR|JUNIOR|NETO|SOBRINHO))?\s*,\s*"
                      r"[A-ZÀ-Ý][a-zà-ÿ''\-]+(?:\s+(?:de|da|do|dos|das|van|von|e)\s+|\s+)*"
                      r"(?:[A-ZÀ-Ý][a-zà-ÿ''\-]+(?:\s+|$))*(?:de|da|do|dos|das)?\s*")
PARAR = set("the a an of and or in on for to with de da do das dos e em no na um uma para por "
            "com como entre sobre ao aos la le les el los".split())


def sem_acento(s):
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()


def palavras(s):
    return [w for w in re.findall(r"[a-z0-9]+", sem_acento(s)) if len(w) > 2 and w not in PARAR]


def jaccard(a, b):
    A, B = set(a), set(b)
    return len(A & B) / max(len(A | B), 1)


def _tira_nomes_extensos(t):
    for _ in range(10):
        m = NOME_EXT.match(t)
        if not m or not m.group(0).strip():
            break
        resto = t[m.end():]
        if resto.startswith(";"):
            t = resto[1:].lstrip()
            continue
        if resto.startswith("."):
            cand = resto[1:].lstrip()
            if re.match(r"[A-ZÀ-Ý“\"]", cand):
                return cand
        break
    return t


# Medido em 2026-10-22 nas referências citadas pelos dois lados que não casaram: a maior parte
# das recusas vinha do título mal extraído, não da falta da obra no OpenAlex. Quatro padrões:
# o capítulo ("In: GOMIDE, A.; PIRES, R. (ed.). Livro"), em que a última marca de autoria era a
# do organizador e o título saía o do livro (ou o nome dele); o nome por extenso ("SILVA, Victo
# José; CHIARINI, Tulio. Título"); a palavra de uma ou duas letras logo depois do autor
# ("ALMEIDA, C. O mercado"); e o formato autor-data ("North, D. C. (1990). Título").
EM = re.compile(r"[.?]\s+(?:In|Em)\s*:", re.I)
APA = re.compile(r"^[^()]{2,200}?,[^()]{0,200}?\(\s*\d{4}[a-z]?\s*\)\.?\s+(?=[A-ZÀ-Ý“\"])")
PARTICULA = r"(?:de|da|do|dos|das|del|van|von|der|y)"
# o que vem depois de uma marca e ainda é autoria: outra inicial, outro sobrenome seguido de
# vírgula (em caixa alta, ou em caixa mista seguido de inicial) ou uma partícula do nome
AUTOR_SEGUE = re.compile(r"(?:[A-ZÀ-Ý]\.(?!\w)|[A-ZÀ-Ý]\s*\((?i:org|orgs|ed|eds|coord|comp)|[A-ZÀ-Ý][A-ZÀ-Ý'’\-]+(?:\s+[A-ZÀ-Ý'’\-]+)*\s*,"
                         r"|[A-ZÀ-Ý][\wÀ-ÿ'’\-]+(?:\s+[\wÀ-ÿ'’\-]+)?\s*,\s*[A-ZÀ-Ý]\."
                         r"|et\s+al\b"
                         rf"|{PARTICULA}(?:\s+{PARTICULA})*(?:\s*[;.,]|\s+et\s+al\b|\s+[A-ZÀ-Ý][\wÀ-ÿ]*[.;,]))")
PALAVRA = re.compile(r"[“\"]?[\wÀ-ÿ]")
# bloco de nomes por extenso em caixa alta: "SOBRENOME, Prenomes; OUTRO, Prenomes (org.). "
_AUTOR_EXT = (r"[A-ZÀ-Ý][A-ZÀ-Ý'’\-]+(?:\s+[A-ZÀ-Ý'’\-]+)*,\s+[A-ZÀ-Ýa-zà-ÿ'’\- ]+?(?:\s[A-ZÀ-Ý]\.)*"
              r"(?:\s*\((?:org|orgs|ed|eds|coord|comp)[a-z]*\.?\))?")
NOMES_EXT = re.compile(rf"^(?:{_AUTOR_EXT}\s*;\s*)*{_AUTOR_EXT}\.\s+(?=[A-ZÀ-Ý“\"])")


def titulo_abnt(txt, limite=230):
    """O título dentro de uma referência ABNT (ou autor-data).

    Em vez de consumir o bloco de autores (frágil: as iniciais confundem-se com a primeira
    palavra do título), localiza onde o bloco TERMINA: a PRIMEIRA marca de autoria (inicial
    seguida de ponto, `et al.`, `(Org.)`, travessão) depois da qual vem uma palavra que não é
    mais autoria. Antes disso corta-se o "In:" do capítulo, para que o bloco do organizador
    não entre na busca.
    """
    s = re.sub(r"\s+", " ", (txt or "").strip())
    m = APA.match(s)
    if m and (len(s[:m.end()]) > 140 or re.search(r"[a-zà-ÿ]{3,}[.?]\s", s[:m.end()].rsplit("(", 1)[0])):
        m = None                  # o "(ano)" é de outra referência colada, não do autor-data
    inst = None if m else INST.match(s)
    if inst and re.search(r"\b[A-ZÀ-Ý]\.", inst.group(0)):
        inst = None               # "MAIA A. G." é pessoa com iniciais, não instituição
    if m:
        t = s[m.end():]
    elif inst:
        t = s[inst.end():]        # autor institucional: o título vem logo depois
    else:
        c = EM.search(s)
        busca = s[:c.start() + 1] if c else s
        fim = ultimo = 0
        for m in MARCA.finditer(busca[:limite]):
            resto = busca[m.end():].lstrip(" ;,.")
            ultimo = m.end()
            if not resto or AUTOR_SEGUE.match(resto):
                continue
            if PALAVRA.match(resto):
                fim = m.end()
                break
        else:
            fim = ultimo          # só autoria depois de cada marca: o título vem após a última
        t = busca[fim:].lstrip(" ;,.")
        t = re.sub(rf"^{PARTICULA}\.\s+", "", t)
        m = INST.match(t)
        if m:
            t = t[m.end():]
        m = NOMES_EXT.match(t)
        if m:
            t = t[m.end():]
        t = _tira_nomes_extensos(t)
    t = VEIC.split(t)[0]
    t = re.split(r"(?<=[a-zà-ÿ0-9\)\"”])\.\s", t)[0]
    t = re.sub(r"\s+\d{1,2}$", "", t.strip(" .;,"))      # "? 2. ed." deixa o "2" pendurado
    return t.strip(" .;,")[:220]


def inventario():
    """chave textual → dados da referência, com quantas obras a citam."""
    chaves = {}
    with gzip.open(TEXTOS, "rt", encoding="utf-8") as f:
        for linha in f:
            r = json.loads(linha)
            vistas = set()
            for x in r.get("referencias") or []:
                k = pares_href.chave_ref(x)
                if not k or k in vistas:
                    continue
                vistas.add(k)
                d = chaves.setdefault(k, {"n_obras": 0, "doi": None, "ano": x.get("ano"),
                                          "autor": x.get("primeiro_autor"), "texto": "",
                                          "interna": bool(x.get("interna"))})
                d["n_obras"] += 1
                t = x.get("texto") or ""
                if len(t) > len(d["texto"]):
                    d["texto"] = t
                if not d["doi"]:
                    d["doi"] = extrai_doi(t) or extrai_doi(x.get("doi"))
    for d in chaves.values():
        d["titulo"] = titulo_abnt(d["texto"])
    return chaves


def _refs_textuais_por_obra():
    """uuid da obra → chaves TEXTUAIS das referências.

    Não se usa `pares_href.referencias_por_obra()` aqui de propósito. Aquela função passou a
    traduzir a chave textual para o identificador canônico — que é justamente o que ESTE
    módulo produz. Chamá-la criaria dependência circular: conforme a resolução avança, as
    chaves que ela devolve deixam de casar com as do `inventario()`, a junção se perde e a
    fila para de pôr as referências-ponte na frente. Foi o que aconteceu: a contagem de
    candidatas a ponte caiu de 137 para 78 entre execuções, sem o dado ter mudado.
    """
    out = {}
    with gzip.open(TEXTOS, "rt", encoding="utf-8") as f:
        for linha in f:
            r = json.loads(linha)
            ks = {k for k in (pares_href.chave_ref(x) for x in r.get("referencias") or []) if k}
            if ks:
                out[r["uuid"]] = ks
    return out


def lados_por_referencia(desde=2010):
    """chave textual → quantas pessoas de cada lado citam. Define a prioridade da fila."""
    decls = pares_href.declaracoes()
    lado = pares_href.lado_por_pessoa(decls, desde)[0]
    refs_obra = _refs_textuais_por_obra()
    obra_pessoas = collections.defaultdict(set)
    for d in decls:
        if d.get("obra") and d.get("pessoa"):
            obra_pessoas[d["obra"]].add(d["pessoa"])
    out = collections.defaultdict(lambda: {"DIEST": 0, "DISET": 0})
    for uuid, ks in refs_obra.items():
        c = collections.Counter(lado.get(p) for p in obra_pessoas.get(uuid, ()))
        if not (c["DIEST"] or c["DISET"]):
            continue
        for k in ks:
            out[k]["DIEST"] += c["DIEST"]
            out[k]["DISET"] += c["DISET"]
    return out


def fila(chaves, lados):
    """Ordem de resolução: ponte primeiro, depois as mais citadas. Determinística."""
    def prio(k):
        L = lados.get(k, {"DIEST": 0, "DISET": 0})
        ponte = 1 if (L["DIEST"] and L["DISET"]) else 0
        return (-ponte, -(L["DIEST"] + L["DISET"]), -chaves[k]["n_obras"], k)
    return sorted((k for k, v in chaves.items() if v["n_obras"] >= MIN_OBRAS), key=prio)


# Versão do extrator de título com que o casamento foi feito. Casamento por título feito com o
# extrator de 2026-10-22 é outro processo e cai num estrato próprio ("titulo_v2"), que só entra
# na fusão depois de uma segunda amostra cega (METODO §46); o casamento por DOI não depende dele.
EXTRATOR = "2026-10-22"


def _registro(w, metodo, score):
    return {"openalex": w.get("id"), "titulo": w.get("display_name"),
            "ano": w.get("publication_year"), "doi": w.get("doi"),
            "tipo": w.get("type"), "citado_por": w.get("cited_by_count"),
            "metodo": metodo, "semelhanca": round(score, 3), "extrator": EXTRATOR}


CAMPOS = "id,display_name,publication_year,doi,type,cited_by_count"


# ───────────────────────── validação de precisão ─────────────────────────
# Regra fixada aqui em 2026-10-22, ANTES de qualquer codificação (METODO §46). Até então a
# fusão nunca tinha passado por amostra cega, e havia casamento errado à vista (a PNAD de um ano
# casada com um artigo sobre os pesos longitudinais da PNAD Contínua).
#
# - Estratos pelo modo de casar: "doi"; "titulo_seguro" (semelhança ≥ JACCARD_SEGURO, sem
#   conferir ano); "titulo_ano" (semelhança entre MIN_JACCARD e JACCARD_SEGURO, com ano ± TOL_ANO).
# - Amostra aleatória por estrato (AMOSTRA_POR_ESTRATO, semente fixa; estrato menor entra
#   inteiro). Além dela, TODAS as referências citadas pelos dois lados que casaram são
#   codificadas, uma a uma, porque são as que viram rótulo de obra-ponte; essas, quando não
#   saem no sorteio, não entram na estimativa do estrato (não são amostra aleatória).
# - Dois codificadores cegos (`data/refs_validacao_codificador_A.json` e `_B.json`, caso →
#   "sim"/"nao") veem só a referência como saiu do PDF e o registro do OpenAlex (título, ano,
#   tipo, DOI), sem o modo nem a semelhança. Pergunta: "são a mesma obra?" (outra edição ou
#   tradução da mesma obra conta como sim; capítulo × livro, resenha, outro ano de publicação
#   periódica ou de pesquisa recorrente contam como não).
# - O caso é correto quando os dois dizem "sim"; com terceiro codificador (`_C.json`), vale a
#   maioria.
# - Estrato validado com precisão ≥ PRECISAO_REFS e ao menos N_MINIMO_REFS casos sorteados.
# - Consequência: caso codificado como errado sai da fusão (volta à chave textual); casamento não
#   codificado de estrato não validado também sai. Nada se apaga: o registro do OpenAlex fica em
#   "candidato", com o motivo, e a regra é reaplicada a cada execução.
SEMENTE_VALIDACAO = 20261022
AMOSTRA_POR_ESTRATO = {"doi": 40, "titulo_seguro": 60, "titulo_ano": 40}
PRECISAO_REFS = 0.90
N_MINIMO_REFS = 20
AMOSTRA_REFS = os.path.join(DATA, "refs_validacao_amostra.json")
LOTE_EXTERNO = os.path.join(RAIZ, "docs", "codificacao_externa", "lote_refs_canonicas.json")
CODIFICADORES_REFS = [os.path.join(DATA, f"refs_validacao_codificador_{c}.json") for c in ("A", "B", "C")]
# Rodada 2 (2026-10-23). O estrato `titulo_v2` nasceu com o extrator de 2026-10-22 e não existia
# quando a rodada 1 foi sorteada: nunca teve amostra, logo nunca foi validado, e por isso 845
# casamentos já achados ficaram fora da fusão com o motivo "estrato_nao_validado". A segunda
# amostra é ADITIVA — a rodada 1 não é re-sorteada (seus 185 casos codificados seguem valendo),
# as chaves já sorteadas não voltam a ser caso e os casos novos têm prefixo próprio.
SEMENTE_VALIDACAO_2 = 20261023
AMOSTRA_POR_ESTRATO_2 = {"titulo_v2": 60}
AMOSTRA_REFS_2 = os.path.join(DATA, "refs_validacao_amostra_2.json")
LOTE_EXTERNO_2 = os.path.join(RAIZ, "docs", "codificacao_externa", "lote_refs_canonicas_2.json")
CODIFICADORES_REFS_2 = [os.path.join(DATA, f"refs_validacao_2_codificador_{c}.json")
                        for c in ("A", "B", "C")]
RODADAS = ((1, AMOSTRA_REFS, LOTE_EXTERNO, CODIFICADORES_REFS,
            AMOSTRA_POR_ESTRATO, SEMENTE_VALIDACAO, "R"),
           (2, AMOSTRA_REFS_2, LOTE_EXTERNO_2, CODIFICADORES_REFS_2,
            AMOSTRA_POR_ESTRATO_2, SEMENTE_VALIDACAO_2, "S"))


def estrato(reg):
    if reg.get("metodo") == "doi":
        return "doi"
    if reg.get("extrator") == EXTRATOR:
        return "titulo_v2"                 # ainda sem amostra própria: não validado
    return "titulo_seguro" if (reg.get("semelhanca") or 0) >= JACCARD_SEGURO else "titulo_ano"


def sorteia_amostra(achados, chaves, pontes, estratos=AMOSTRA_POR_ESTRATO,
                    semente=SEMENTE_VALIDACAO, prefixo="R", ja_sorteadas=()):
    """Casos de validação: sorteio por estrato + censo das referências-ponte resolvidas.

    `ja_sorteadas` são as chaves que já viraram caso em rodada anterior: não voltam a ser
    sorteadas nem recenseadas, para que a codificação da rodada anterior continue valendo.
    """
    import random
    escolhidas = {}
    for e, n in estratos.items():
        pop = sorted(k for k, v in achados.items() if estrato(v) == e and k not in ja_sorteadas)
        rng = random.Random(f"{semente}:{e}")
        for k in rng.sample(pop, min(n, len(pop))):
            escolhidas[k] = True
    for k in sorted(pontes):
        if k in achados and k not in ja_sorteadas:
            escolhidas.setdefault(k, False)
    ordem = sorted(escolhidas)
    random.Random(semente).shuffle(ordem)                 # a ordem não revela o estrato
    casos = []
    for i, k in enumerate(ordem):
        v = achados[k]
        casos.append({"caso": f"{prefixo}{i:03d}", "chave": k, "estrato": estrato(v),
                      "sorteada": escolhidas[k], "ponte": k in pontes,
                      "referencia": re.sub(r"\s+", " ", chaves[k]["texto"]).strip()[:600],
                      "openalex": {"titulo": v.get("titulo"), "ano": v.get("ano"),
                                   "tipo": v.get("tipo"), "doi": v.get("doi")}})
    return casos


def lote_cego(casos):
    """O que o codificador vê: sem chave, estrato, sorteio nem semelhança."""
    return [{"caso": c["caso"], "referencia": c["referencia"], "openalex": c["openalex"]} for c in casos]


def validacao_refs():
    """(veredito por chave, resumo por estrato, situação). Sem codificação: ({}, {}, motivo)."""
    casos, Jrs, lidas = [], [], []
    for n, amostra_p, _lote, cods, _estr, _sem, _pref in RODADAS:
        if not os.path.exists(amostra_p):
            continue
        with open(amostra_p, encoding="utf-8") as f:
            cs = json.load(f)["casos"]
        Jr = []
        for p in cods:
            if os.path.exists(p):
                with open(p, encoding="utf-8") as f:
                    Jr.append({k: v for k, v in json.load(f).items() if not k.startswith("_")})
        if len(Jr) < 2:
            continue              # rodada sorteada e ainda não codificada: fica de fora inteira
        casos += cs
        Jrs.append(Jr)
        lidas.append(n)
    if not casos:
        return {}, {}, "amostra não sorteada, ou codificação pendente (dois codificadores cegos)"
    m = min(len(Jr) for Jr in Jrs)        # só os codificadores presentes em TODAS as rodadas lidas
    J = [{k: v for Jr in Jrs for k, v in Jr[i].items()} for i in range(m)]
    faltam = {c["caso"] for c in casos} - set.intersection(*(set(j) for j in J))
    assert not faltam, f"codificação incompleta: {sorted(faltam)[:5]}"
    veredito = {}
    for c in casos:
        sins = sum(j[c["caso"]] == "sim" for j in J)
        veredito[c["chave"]] = sins == len(J) if len(J) == 2 else sins * 2 > len(J)
    resumo = {}
    for e in {**AMOSTRA_POR_ESTRATO, **AMOSTRA_POR_ESTRATO_2}:
        cs = [c for c in casos if c["estrato"] == e and c["sorteada"]]
        ok = sum(veredito[c["chave"]] for c in cs)
        prec = ok / len(cs) if cs else 0.0
        resumo[e] = {"n": len(cs), "corretos": ok, "precisao": round(prec, 3),
                     "validado": len(cs) >= N_MINIMO_REFS and prec >= PRECISAO_REFS}
    pontes = [c for c in casos if c["ponte"]]
    resumo["pontes_codificadas"] = {"n": len(pontes), "corretos": sum(veredito[c["chave"]] for c in pontes)}
    # concordância entre os dois primeiros codificadores
    a, b = J[0], J[1]
    ks = [c["caso"] for c in casos]
    po = sum(a[k] == b[k] for k in ks) / len(ks)
    pa, pb = (sum(x[k] == "sim" for k in ks) / len(ks) for x in (a, b))
    pe = pa * pb + (1 - pa) * (1 - pb)
    resumo["concordancia_A_B"] = {"acordo": round(po, 3),
                                  "kappa": round((po - pe) / (1 - pe), 3) if pe < 1 else None}
    return veredito, resumo, f"{len(J)} codificadores · rodadas {','.join(str(n) for n in lidas)}"


def reconfere(reg, ref):
    """Motivo para tirar um casamento já aceito, se o título bem extraído não o sustenta.

    Os casamentos anteriores a 2026-10-22 foram feitos com o extrator antigo, que no capítulo
    pegava o título do livro e na linha com duas referências coladas pegava a segunda. Reaplica-
    -se a MESMA regra de aceitação com o título de hoje: por título, semelhança ≥ JACCARD_SEGURO
    ou ≥ MIN_JACCARD com ano ± TOL_ANO; por DOI, a conferência cruzada (≥ MIN_CRUZADO).
    """
    tit = ref["titulo"]
    if len(tit) < 15:
        return None                                   # título inutilizável: nada a reconferir
    s = jaccard(palavras(tit), palavras(reg.get("titulo")))
    if reg.get("metodo") == "doi":
        return None if s >= MIN_CRUZADO else "reconferencia_titulo"
    dif = abs((reg.get("ano") or 0) - (ref["ano"] or 0)) if ref["ano"] else 99
    ok = s >= JACCARD_SEGURO or (s >= MIN_JACCARD and dif <= TOL_ANO)
    return None if ok else "reconferencia_titulo"


def aplica_validacao(achados, recusas, veredito, resumo):
    """Tira da fusão o que a validação recusou; o registro fica em `candidato`."""
    if not resumo:
        return
    for k in list(achados):
        v = achados[k]
        e = estrato(v)
        if k in veredito:
            if veredito[k]:
                v["validacao"] = "conferida"
                continue
            motivo = "recusado_na_validacao"
        elif resumo.get(e, {}).get("validado"):
            v["validacao"] = "estrato_validado"
            continue
        else:
            motivo = "estrato_nao_validado"
        recusas[k] = {"openalex": None, "motivo": motivo, "candidato": achados.pop(k)}


def por_doi(chave_api, pendentes, chaves, achados, gasto, recusas_doi):
    """Resolve em lote as referências que já trazem DOI no texto."""
    comdoi = [k for k in pendentes if chaves[k]["doi"]]
    for i in range(0, len(comdoi), LOTE_DOI):
        if gasto[0] >= gasto[1]:
            return
        bloco = comdoi[i:i + LOTE_DOI]
        alvo = "|".join(chaves[k]["doi"] for k in bloco)
        try:
            r = net.get_json(net.url_with("https://api.openalex.org/works",
                                          {"filter": f"doi:{alvo}", "per_page": LOTE_DOI,
                                           "select": CAMPOS, "api_key": chave_api}))
        except Exception as e:                                   # noqa: BLE001
            print(f"  lote de DOI falhou: {str(e)[:70]}", file=sys.stderr)
            gasto[0] += 1
            continue
        gasto[0] += 1
        porta = {}
        for w in r.get("results", []):
            d = (w.get("doi") or "").replace("https://doi.org/", "").lower()
            porta[d] = w
        for k in bloco:
            w = porta.get(chaves[k]["doi"].lower())
            if not w:
                continue
            # Conferência cruzada: DOI é exato SE foi lido direito, e nem sempre foi.
            # Se o título extraído é utilizável e não se parece nada com o que voltou,
            # recusa-se o casamento e a referência cai na busca por título.
            tit = chaves[k]["titulo"]
            s = jaccard(palavras(tit), palavras(w.get("display_name"))) if len(tit) >= 15 else None
            if s is not None and s < MIN_CRUZADO:
                recusas_doi[k] = round(s, 3)
                continue
            achados[k] = _registro(w, "doi", 1.0 if s is None else max(s, 0.9))


def por_titulo(chave_api, k, chaves, gasto):
    """Resolve uma referência pelo título. Devolve registro aceito ou motivo da recusa."""
    tit = chaves[k]["titulo"]
    if len(tit) < 15:
        return None, "titulo_curto"
    busca = re.sub(r"\s+", " ", re.sub(r"[,|&:\"'()\[\]{}]", " ", tit)).strip()[:150]
    try:
        r = net.get_json(net.url_with("https://api.openalex.org/works",
                                      {"filter": f"title.search:{busca}", "per_page": 5,
                                       "select": CAMPOS, "api_key": chave_api}))
    except Exception as e:                                       # noqa: BLE001
        gasto[0] += 1
        return None, f"erro:{str(e)[:40]}"
    gasto[0] += 1
    pt = palavras(tit)
    ano = chaves[k]["ano"]
    melhor, melhor_s = None, 0.0
    for w in r.get("results", []):
        s = jaccard(pt, palavras(w.get("display_name")))
        if s > melhor_s:
            melhor, melhor_s = w, s
    if not melhor:
        return None, "sem_candidato"
    dif = abs((melhor.get("publication_year") or 0) - (ano or 0)) if ano else 99
    if melhor_s >= JACCARD_SEGURO or (melhor_s >= MIN_JACCARD and dif <= TOL_ANO):
        return _registro(melhor, "titulo", melhor_s), None
    return None, f"semelhanca_{melhor_s:.2f}_ano_{dif}"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--orcamento", type=int, default=ORCAMENTO,
                    help="chamadas ao OpenAlex nesta execução")
    ap.add_argument("--so-relatar", action="store_true")
    ap.add_argument("--amostra", action="store_true",
                    help="sorteia a amostra de validação e grava o lote cego (não chama a rede)")
    ap.add_argument("--rodada", type=int, default=max(r[0] for r in RODADAS),
                    help="qual rodada de validação sortear com --amostra")
    ap.add_argument("--refazer", action="store_true",
                    help="volta a buscar as recusas cujo título extraído mudou desde a busca")
    a = ap.parse_args(argv)

    anterior = {}
    if os.path.exists(SAIDA):
        with open(SAIDA, encoding="utf-8") as f:
            anterior = json.load(f).get("referencias", {})

    chaves = inventario()
    lados = lados_por_referencia()
    ordem = fila(chaves, lados)
    achados = {k: v for k, v in anterior.items() if v.get("openalex")}
    # o que a validação tirou volta a ser candidato: a regra é reaplicada a cada execução
    achados.update({k: v["candidato"] for k, v in anterior.items() if v.get("candidato")})
    for v in achados.values():
        v.pop("validacao", None)
    recusas = {k: v for k, v in anterior.items() if k not in achados}

    if a.amostra:
        pontes = {k for k in ordem if lados.get(k, {}).get("DIEST") and lados.get(k, {}).get("DISET")}
        sel = [r for r in RODADAS if r[0] == a.rodada]
        assert sel, f"rodada {a.rodada} não declarada em RODADAS"
        _n, amostra_p, lote_p, _cods, estratos, semente, prefixo = sel[0]
        ja = set()
        for m_, p_ant, *_ in RODADAS:          # chaves das rodadas anteriores não voltam a ser caso
            if m_ < a.rodada and os.path.exists(p_ant):
                with open(p_ant, encoding="utf-8") as f:
                    ja |= {c["chave"] for c in json.load(f)["casos"]}
        casos = sorteia_amostra(achados, chaves, pontes, estratos, semente, prefixo, ja)
        with open(amostra_p, "w", encoding="utf-8", newline="\n") as f:
            json.dump({"_doc": "Amostra de validação da fusão PDF × OpenAlex (METODO §46). Regra fixada "
                               "em src/enriquece_refs.py antes da codificação.",
                       "rodada": a.rodada, "semente": semente, "casos": casos},
                      f, ensure_ascii=False, indent=1)
        with open(lote_p, "w", encoding="utf-8", newline="\n") as f:
            json.dump(lote_cego(casos), f, ensure_ascii=False, indent=1)
        n = collections.Counter((c["estrato"], c["sorteada"]) for c in casos)
        print(f"→ {len(casos)} casos {dict(n)}", file=sys.stderr)
        return 0

    chave_api = os.environ.get("OPENALEX_API_KEY")
    if not a.so_relatar and (not chave_api or net.OFFLINE):
        # sem credencial (ou offline) não se busca nada: só se reaplicam a reconferência e a
        # validação ao que já foi resolvido. É assim que o passo roda no build offline.
        print("sem OPENALEX_API_KEY ou com NET_OFFLINE=1: nenhuma busca; só reconferência e "
              "validação do que já está resolvido", file=sys.stderr)
        a.so_relatar = True
    if not a.so_relatar:
        gasto = [0, a.orcamento]
        def refazer(k):
            r = recusas[k]
            if r.get("motivo") == "reconferencia_titulo":
                return a.refazer                      # casou com título mal extraído: rebusca
            if r.get("candidato"):
                return False                          # recusado pela validação: não se rebusca
            if (r.get("motivo") or "").startswith("erro"):
                return True                           # erro de rede não é veredito
            return a.refazer and r.get("titulo_buscado") != chaves[k]["titulo"]
        pendentes = [k for k in ordem if k not in achados and (k not in recusas or refazer(k))]
        recusas_doi = {}
        por_doi(chave_api, pendentes, chaves, achados, gasto, recusas_doi)
        for k in pendentes:
            if k in achados:
                recusas.pop(k, None)
        for k in pendentes:
            if gasto[0] >= gasto[1]:
                break
            if k in achados:
                continue
            reg, motivo = por_titulo(chave_api, k, chaves, gasto)
            if reg:
                achados[k] = reg
                recusas.pop(k, None)
            else:
                recusas[k] = {"openalex": None, "motivo": motivo, "titulo_buscado": chaves[k]["titulo"]}
        print(f"chamadas nesta execução: {gasto[0]} de {a.orcamento}", file=sys.stderr)

    for k in list(achados):
        motivo = reconfere(achados[k], chaves[k]) if k in chaves else None
        if motivo:
            recusas[k] = {"openalex": None, "motivo": motivo, "candidato": achados.pop(k),
                          "titulo_buscado": chaves[k]["titulo"]}
    veredito, resumo, situacao = validacao_refs()
    if resumo:
        # informativo, não decide nada: a precisão do que sobra depois da reconferência
        with open(AMOSTRA_REFS, encoding="utf-8") as f:
            casos = json.load(f)["casos"]
        for e in AMOSTRA_POR_ESTRATO:
            cs = [c["chave"] for c in casos if c["estrato"] == e and c["sorteada"] and c["chave"] in achados]
            resumo[e]["apos_reconferencia"] = {"n": len(cs), "corretos": sum(veredito[k] for k in cs)}
    aplica_validacao(achados, recusas, veredito, resumo)
    tudo = dict(recusas)
    tudo.update(achados)
    n_ponte = sum(1 for k in ordem if lados.get(k, {}).get("DIEST") and lados.get(k, {}).get("DISET"))
    ponte_res = sum(1 for k in ordem
                    if lados.get(k, {}).get("DIEST") and lados.get(k, {}).get("DISET")
                    and k in achados)
    # obras distintas depois da fusão: variantes textuais com o mesmo identificador colapsam
    por_oa = collections.Counter(v["openalex"] for v in achados.values())
    colapsos = sum(n - 1 for n in por_oa.values() if n > 1)
    out = {
        "_doc": ("Referências dos PDFs do Ipea resolvidas no OpenAlex. Camada de enriquecimento "
                 "anterior a qualquer análise (D-fusao, 2026-10-05). chave textual → registro "
                 "canônico. Quem não resolve fica com openalex=null e o motivo."),
        "_parametros": {"MIN_OBRAS": MIN_OBRAS, "MIN_JACCARD": MIN_JACCARD,
                        "JACCARD_SEGURO": JACCARD_SEGURO, "TOL_ANO": TOL_ANO,
                        "LOTE_DOI": LOTE_DOI},
        "cobertura": {
            "referencias_distintas_no_corpus": len(chaves),
            "na_fila_citadas_por_2_ou_mais": len(ordem),
            "resolvidas": len(achados),
            "nao_resolvidas": len(recusas),
            "candidatas_a_ponte": n_ponte,
            "candidatas_a_ponte_resolvidas": ponte_res,
            "variantes_textuais_colapsadas": colapsos,
        },
        "validacao": {"situacao": situacao, "regra": {"precisao_minima": PRECISAO_REFS,
                                                      "n_minimo": N_MINIMO_REFS,
                                                      "amostra_por_estrato": AMOSTRA_POR_ESTRATO},
                      "estratos": resumo},
        "doi_recusado_por_titulo_divergente": len(recusas_doi) if not a.so_relatar else None,
        "motivos_de_recusa": dict(collections.Counter(
            re.sub(r"[\d.]+", "N", v.get("motivo") or "?") for v in recusas.values()).most_common()),
        "referencias": {k: tudo[k] for k in sorted(tudo)},
    }
    with open(SAIDA, "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, ensure_ascii=False, indent=1, sort_keys=True)
    c = out["cobertura"]
    print(f"→ {SAIDA}", file=sys.stderr)
    print(f"fila {c['na_fila_citadas_por_2_ou_mais']:,} · resolvidas {c['resolvidas']:,} · "
          f"ponte {c['candidatas_a_ponte_resolvidas']}/{c['candidatas_a_ponte']} · "
          f"variantes colapsadas {c['variantes_textuais_colapsadas']}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
