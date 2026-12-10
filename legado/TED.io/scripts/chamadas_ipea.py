"""Lista as chamadas de bolsa do Ipea (página de bolsas) e extrai projeto, ano, programa e PDFs.

Uso: python3 scripts/chamadas_ipea.py <id_minimo> <saida.json>
Percorre a listagem paginada até encontrar chamadas com id menor que id_minimo. Uma requisição por vez.
"""
import html, json, re, subprocess, sys, time

BASE = "https://www.ipea.gov.br"


def get(url):
    for _ in range(3):
        r = subprocess.run(["curl", "-sSL", "--compressed", "--max-time", "40", url], capture_output=True)
        if r.returncode == 0 and r.stdout:
            return r.stdout.decode("utf-8", "ignore")
        time.sleep(2)
    return ""


def texto(t):
    s = re.sub(r"<script.*?</script>|<style.*?</style>", "", t, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s)))


idmin, saida = int(sys.argv[1]), sys.argv[2]
links, start = [], 0
while True:
    t = get(f"{BASE}/portal/bolsas-de-pesquisa-lista?start={start}")
    ls = re.findall(r'href="(/portal/bolsas-de-pesquisa-lista/(\d+)-[^"]+)"', t)
    if not ls:
        break
    novos = [(u, int(i)) for u, i in dict.fromkeys(ls)]
    links += novos
    if min(i for _, i in novos) < idmin:
        break
    start += 10
    time.sleep(0.3)
print(len(links), "chamadas listadas", file=sys.stderr)
out = []
for u, i in links:
    if i < idmin:
        continue
    t = get(BASE + u)
    s = texto(t)
    m = re.search(r"Projeto:\s*(.+?)\s+(?:Início das bolsas|Prazo de inscrição|\d{2} \()", s)
    ano = re.search(r"Ano:\s*(\d{4})", s)
    prog = re.search(r"Programa:\s*(\S+)", s)
    pdfs = sorted(set(re.findall(r'(images/[^"\s]+?\.pdf)', t)))
    titulo = re.search(r"<title>([^<]+)</title>", t)
    out.append({"id": i, "url": BASE + u, "titulo": titulo.group(1).strip() if titulo else "",
                "projeto": re.split(r"\s+Arquivos?:", m.group(1))[0].strip(" “”\".") if m else "", "ano": ano.group(1) if ano else "",
                "programa": prog.group(1) if prog else "", "pdfs": [BASE + "/portal/" + p for p in pdfs]})
    time.sleep(0.3)
from sanear_chamadas import sanear  # retira endereços de PDF com nome de pessoa
out = sanear(out)
json.dump(out, open(saida, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(len(out), "chamadas gravadas", file=sys.stderr)
