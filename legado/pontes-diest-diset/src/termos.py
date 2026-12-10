"""Vocabulário: chave canônica de termo e log-odds com prior informativo (só stdlib).

Biblioteca, sem passo no pipeline. As funções viviam em `src/analysis.py`, a camada antiga de
lotação inferida, aposentada em 2026-10-19 (METODO §44). Mudaram de casa sem mudar de conta:
`presenca.termos_por_obra` usa `canon_termo` e `carrega_equivalencias`; `perfil.py` usa
`log_odds`. Uma medida, um lugar: quem precisar destas definições importa daqui.
"""
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import load_json  # noqa: E402


def log_odds(counts_a, counts_b, prior, alpha0=None):
    """Monroe et al. (2008): log-odds com prior de Dirichlet informativo → z-scores."""
    na, nb, n0 = sum(counts_a.values()), sum(counts_b.values()), sum(prior.values())
    alpha0 = alpha0 or max(100.0, 0.01 * n0)
    z = {}
    for w in set(counts_a) | set(counts_b):
        aw = alpha0 * prior.get(w, 0.5) / n0
        ya, yb = counts_a.get(w, 0), counts_b.get(w, 0)
        la = math.log((ya + aw) / (na + alpha0 - ya - aw))
        lb = math.log((yb + aw) / (nb + alpha0 - yb - aw))
        var = 1.0 / (ya + aw) + 1.0 / (yb + aw)
        z[w] = (la - lb) / math.sqrt(var)
    return z


def _singular(w):
    if len(w) <= 4:
        return w
    # as formas acentuadas vêm antes: os termos chegam com acento, e sem estas regras
    # "Inovações" virava "Inovaçõe" e não se juntava a "Inovação" (corrigido em 2026-10-11)
    for a, b in (("ões", "ão"), ("ães", "ão"), ("éis", "el"), ("óis", "ol"),
                 ("oes", "ao"), ("aes", "ao"), ("ais", "al"), ("eis", "el"), ("res", "r"),
                 ("zes", "z"), ("ns", "m"), ("s", "")):
        if w.endswith(a):
            return w[:-len(a)] + b
    return w


def carrega_equivalencias():
    """data/equivalencias_termos.json → (exceções, manuais). Sem o arquivo, só a regra."""
    try:
        eq = load_json("equivalencias_termos.json")
    except (FileNotFoundError, OSError):
        return set(), {}
    return set(eq["excecoes"]["termos"]), {x["de"]: x["para"] for x in eq["manuais"]["pares"]}


def canon_termo(t, excecoes=frozenset(), manuais=None):
    """P18: chave canônica de um termo normalizado (singular por palavra, sem hífen)."""
    if t in excecoes:
        return t
    k = " ".join(_singular(w) for w in re.findall(r"\w+", t.replace("-", "")))
    k = (manuais or {}).get(k, k)
    return k
