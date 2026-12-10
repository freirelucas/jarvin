"""Lê a relação mensal de bolsistas do Ipea (PDF) e grava uma linha por bolsista,
sem nome e sem CPF: unidade, projeto, programa, modalidade, início, término, valor, moeda.

Uso: python3 scripts/bolsistas_por_projeto.py <pdf> <saida.csv>
Fonte: https://www.ipea.gov.br/portal/coluna-1/acesso-a-informacao/bolsistas

Método: cada registro é ancorado na palavra do CPF mascarado (***.nnn.nnn.**);
as palavras da página vão para o registro cuja âncora está mais próxima na vertical,
e para a coluna pela posição horizontal do cabeçalho.
"""
import csv
import re
import sys

import pdfplumber

COLS = [("unidade", 0, 100), ("cpf", 100, 180), ("nome", 180, 285), ("projeto", 285, 428),
        ("programa", 428, 478), ("modalidade", 478, 610), ("datas", 610, 740),
        ("valor", 740, 790), ("moeda", 790, 9999)]
CPF = re.compile(r"^\*\*\*\.\d{3}\.\d{3}\.\*\*$")


def col(x):
    for nome, a, b in COLS:
        if a <= x < b:
            return nome
    return None


def main(pdf_path, out_path):
    regs = []
    total = None
    with pdfplumber.open(pdf_path) as pdf:
        for pg in pdf.pages:
            ws = pg.extract_words()
            txt = pg.extract_text() or ""
            m = re.search(r"Contagem Geral\s+(\d+)\s+R\$\s*([\d.,]+)", txt)
            if m:
                total = (int(m.group(1)), m.group(2))
            anc = [w for w in ws if CPF.match(w["text"])]
            fim = min((w["top"] for w in ws if w["text"] == "Contagem"), default=9e9)
            # fronteiras de linha: bordas horizontais finas da coluna de projeto
            bords = sorted({round(r["top"], 1) for r in pg.rects if r["height"] < 2 and 280 <= r["x0"] <= 290 and r["width"] > 50})
            bords = [b for b in bords if b < fim] + [min(fim, pg.height)]
            for a, b in zip(bords, bords[1:]):
                ws_b = [w for w in ws if a <= w["top"] < b and not (w["text"] in ("Setembro", "2026") and w["top"] < 60)]
                if not ws_b:
                    continue
                cpf = [w for w in ws_b if CPF.match(w["text"])]
                rec = {c[0]: [] for c in COLS}
                for w in ws_b:
                    c = col(w["x0"])
                    if c:
                        rec[c].append((w["top"], w["x0"], w["text"]))
                tem_datas = any(re.match(r"\d{2}/\d{2}/\d{4}", t) for _, _, t in rec["datas"])
                if not cpf and tem_datas:  # registro sem CPF (pesquisador internacional)
                    rec["cpf"].append((0, 0, "sem CPF"))
                    cpf = [1]
                if cpf or not regs:
                    if any(t in ("Unidade", "Bolsista") and c == "unidade" for c in rec for _, _, t in rec[c]) and not cpf:
                        continue
                    regs.append({k: v for k, v in rec.items()})
                else:  # continuação do registro da página anterior
                    for k, v in rec.items():
                        regs[-1][k].extend([(t + 1e4, x, s_) for t, x, s_ in v])
    regs = [{k: " ".join(t for _, _, t in sorted(v)) for k, v in r.items()} for r in regs if r["cpf"]]
    out = []
    for r in regs:
        datas = re.findall(r"\d{2}/\d{2}/\d{4}", r["datas"])
        val = re.findall(r"\d[\d.]*,\d{2}", r["valor"])
        if "US$" in r["moeda"]:
            val = [v.replace(",", "") for v in re.findall(r"\d[\d,]*\.\d{2}", r["valor"])]
            val = [v.replace(".", ",") for v in val]
        out.append({"unidade": r["unidade"], "projeto": re.sub(r"\s+", " ", r["projeto"]).strip(" “”\""),
                    "programa": r["programa"], "modalidade": r["modalidade"],
                    "inicio": datas[0] if datas else "", "termino": datas[1] if len(datas) > 1 else "",
                    "valor": val[0].replace(".", "").replace(",", ".") if val else "", "moeda": r["moeda"]})
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    print(len(out), "registros; contagem geral no documento:", total)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
