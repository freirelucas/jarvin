"""Baixa da API pública do Transferegov os TEDs em que o Ipea é a unidade descentralizada (recebe o crédito).

Uso: python3 scripts/transferegov_ted.py
API: https://api.transferegov.gestao.gov.br/ted/ (PostgREST; documentação em https://docs.api.transferegov.gestao.gov.br/ted/)
Saída: dados/brutos/transferegov_ted_ipea.json. Uma requisição por vez, com espera.
"""
import json, subprocess, sys, time, urllib.parse
from pathlib import Path

BASE = "https://api.transferegov.gestao.gov.br/ted/"
R = Path(__file__).resolve().parent.parent


def get(tabela, filtro):
    out, off = [], 0
    while True:
        url = f"{BASE}{tabela}?{filtro}&limit=1000&offset={off}"
        for _ in range(4):
            r = subprocess.run(["curl", "-sS", "--max-time", "60", "-A", "Mozilla/5.0", url], capture_output=True)
            try:
                d = json.loads(r.stdout)
                break
            except Exception:
                time.sleep(3)
        else:
            raise SystemExit(f"falha em {url}")
        if isinstance(d, dict):
            raise SystemExit(f"{url}: {d}")
        out += d
        if len(d) < 1000:
            return out
        off += 1000
        time.sleep(0.5)


def em(campo, ids):
    return f"{campo}=in.({','.join(str(i) for i in ids)})"


def lotes(tabela, campo, ids, n=80):
    out = []
    for i in range(0, len(ids), n):
        out += get(tabela, em(campo, ids[i:i + n]))
        time.sleep(0.5)
    return out


planos = get("plano_acao", "or=(sigla_unidade_descentralizada.eq.IPEA,unidade_descentralizada.ilike.*Pesquisa%20Econ*Aplicada*)")
ids = sorted({p["id_plano_acao"] for p in planos})
print(len(planos), "planos de ação com o Ipea como unidade descentralizada", file=sys.stderr)
progs = lotes("programa", "id_programa", sorted({p["id_programa"] for p in planos}))
metas = lotes("plano_acao_meta", "id_plano_acao", ids)
etapas = lotes("plano_acao_etapa", "id_meta", sorted({m["id_meta"] for m in metas}))
termos = lotes("termo_execucao", "id_plano_acao", ids)
notas = lotes("nota_credito", "id_plano_acao", ids)
eventos = lotes("evento", "id_nota", sorted({n["id_nota"] for n in notas})) if notas else []
pfs = lotes("programacao_financeira", "id_plano_acao", ids)
trfs = lotes("trf", "id_programacao", sorted({p["id_programacao"] for p in pfs})) if pfs else []
out = {"coleta": time.strftime("%Y-%m-%d"), "api": BASE, "planos": planos, "programas": progs, "metas": metas, "etapas": etapas,
       "termos": termos, "notas_credito": notas, "eventos": eventos, "programacoes_financeiras": pfs, "trf": trfs}
json.dump(out, open(R / "dados/brutos/transferegov_ted_ipea.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print({k: len(v) for k, v in out.items() if isinstance(v, list)}, file=sys.stderr)
