"""Segundo método de temas (LDA) e frentes temáticas na cauda longa de projetos.

Sem rede. Entradas: dados/curados/corpus_projetos_2026-09.json, categorias_projetos_2026-09.json e
bolsistas_por_projeto_2026-09.json. Pré-processamento idêntico ao de scripts/nlp_projetos.py (mesma função de
normalização e mesmas palavras retiradas, lidas daquele arquivo).

1. LDA (scikit-learn, variacional em lote): contagem de palavras (unigramas, min_df=2, max_df=0,4), K igual ao
   número de grupos do agrupamento por consenso, 20 sementes; fica a execução de maior verossimilhança aproximada.
   Estabilidade: índice de Rand ajustado (ARI) médio do tópico dominante entre pares de execuções.
2. Comparação com o agrupamento: tabela cruzada grupo x tópico dominante, pareamento ótimo (método húngaro), ARI.
   Projeto de "núcleo" = tópico dominante é o par do seu grupo e pesa pelo menos 0,5; os demais são "fronteira".
3. Frentes na cauda: entre projetos com 1 a 3 bolsistas, grupos por ligação completa sobre a distância do cosseno
   no espaço LSA de 15 dimensões (TF-IDF como em nlp_projetos.py), corte em 0,5: todo par do grupo tem semelhança
   de pelo menos 0,5. Frente = grupo com 3 ou mais projetos. Sensibilidade nos cortes 0,4 e 0,6.

Saídas (dados/curados): lda_projetos_2026-09.json; lda_projeto_topico_2026-09.csv (formato longo: uma linha por
projeto e tópico); frentes_cauda_2026-09.csv (uma linha por projeto da cauda).
"""
import csv, json, re, unicodedata
from itertools import combinations
from pathlib import Path
import numpy as np
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.optimize import linear_sum_assignment
from scipy.spatial.distance import pdist
from sklearn.decomposition import LatentDirichletAllocation, TruncatedSVD
from sklearn.feature_extraction.text import CountVectorizer, TfidfVectorizer
from sklearn.metrics import adjusted_rand_score
from sklearn.preprocessing import normalize

R = Path(__file__).resolve().parent.parent
CUR = R / "dados" / "curados"
# mesma normalização e mesmas palavras retiradas do agrupamento
_pre = (R / "scripts" / "nlp_projetos.py").read_text(encoding="utf-8").split("corpus = json.load")[0]
_ns = {"__file__": str(R / "scripts" / "nlp_projetos.py")}
exec(_pre, _ns)
norm = _ns["norm"]

corpus = json.load(open(CUR / "corpus_projetos_2026-09.json", encoding="utf-8"))
cat = json.load(open(CUR / "categorias_projetos_2026-09.json", encoding="utf-8"))
assert [c["projeto"] for c in corpus] == [p["projeto"] for p in cat["projetos"]], "corpus e categorias fora de ordem"
grupo = np.array([p["grupo"] for p in cat["projetos"]])
n_bols = np.array([c["n"] for c in corpus])
docs = [norm((c["projeto"] + " ") * 3 + c["texto"]) for c in corpus]
K = int(cat["k"]); SEMENTES = 20

# ---------- 1. LDA ----------
cv = CountVectorizer(min_df=2, max_df=0.4)
Xc = cv.fit_transform(docs); vocab = np.array(cv.get_feature_names_out())
runs = []
for s in range(SEMENTES):
    m = LatentDirichletAllocation(n_components=K, random_state=s, learning_method="batch", max_iter=200)
    th = m.fit_transform(Xc)
    runs.append((m.score(Xc), s, m, th))
dom_runs = [r[3].argmax(1) for r in runs]
ari_pares = [adjusted_rand_score(a, b) for a, b in combinations(dom_runs, 2)]
ll, semente, lda, theta = max(runs, key=lambda r: r[0])
dom = theta.argmax(1)
phi = lda.components_ / lda.components_.sum(1, keepdims=True)
termos = [vocab[np.argsort(-phi[k])[:12]].tolist() for k in range(K)]

# ---------- 2. comparação ----------
gs = sorted(set(grupo.tolist()))
tab = np.array([[int(((grupo == g) & (dom == k)).sum()) for k in range(K)] for g in gs])
li, co = linear_sum_assignment(-tab)
par = {gs[i]: int(k) for i, k in zip(li, co)}             # grupo -> tópico pareado
ari = float(adjusted_rand_score(grupo, dom))
ari_base = float(np.mean([adjusted_rand_score(grupo, d) for d in dom_runs]))
projetos = []
for i, c in enumerate(corpus):
    ordem = np.argsort(-theta[i])
    nucleo = bool(par[int(grupo[i])] == int(dom[i]) and theta[i, dom[i]] >= 0.5)
    projetos.append({"i": i, "projeto": c["projeto"], "n": int(c["n"]), "grupo": int(grupo[i]), "topico": int(dom[i]) + 1,
                     "peso": round(float(theta[i, dom[i]]), 3), "segundo": int(ordem[1]) + 1, "peso_segundo": round(float(theta[i, ordem[1]]), 3),
                     "nucleo": nucleo, "com_texto": len(c["texto"]) > 300, "theta": [round(float(x), 3) for x in theta[i]]})

# ---------- 3. frentes na cauda ----------
tf = TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_df=0.4, sublinear_tf=True)
Z = normalize(TruncatedSVD(n_components=15, random_state=7).fit_transform(tf.fit_transform(docs)))
cauda = np.where(n_bols <= 3)[0]
Lc = linkage(pdist(Z[cauda], metric="cosine"), method="complete")
def frentes(corte):
    lab = fcluster(Lc, corte, "distance")
    grupos = [cauda[lab == l] for l in set(lab)]
    return lab, [g for g in grupos if len(g) >= 3]
CORTE = 0.5
lab, fr = frentes(CORTE)
sens = {str(c): {"frentes": len(frentes(c)[1]), "projetos": int(sum(len(g) for g in frentes(c)[1])),
                 "bolsistas": int(sum(n_bols[g].sum() for g in frentes(c)[1]))} for c in (0.4, 0.5, 0.6)}
Xt = tf.transform(docs).toarray(); tv = np.array(tf.get_feature_names_out())
fr = sorted(fr, key=lambda g: -n_bols[g].sum())
frentes_out, frente_de = [], {}
for j, g in enumerate(fr, 1):
    dif = Xt[g].mean(0) - np.delete(Xt, g, 0).mean(0)
    sim = 1 - pdist(Z[g], metric="cosine")
    frentes_out.append({"frente": j, "projetos": [int(i) for i in g], "n_projetos": int(len(g)), "bolsistas": int(n_bols[g].sum()),
                        "termos": tv[np.argsort(-dif)[:8]].tolist(), "semelhanca_minima": round(float(sim.min()), 3),
                        "so_titulo": int(sum(1 for i in g if len(corpus[i]["texto"]) <= 300))})
    for i in g:
        frente_de[int(i)] = j

out = {"parametros": {"k": K, "sementes": SEMENTES, "semente_escolhida": int(semente), "vocabulario": int(len(vocab)), "min_df": 2, "max_df": 0.4,
                      "titulo_peso": 3, "criterio_execucao": "maior verossimilhança aproximada (score) entre as sementes",
                      "nucleo": "tópico dominante é o par do grupo e pesa pelo menos 0,5", "corte_frentes": CORTE, "lsa_dim": 15},
       "estabilidade_ari_entre_sementes": {"media": round(float(np.mean(ari_pares)), 3), "minimo": round(float(np.min(ari_pares)), 3), "maximo": round(float(np.max(ari_pares)), 3)},
       "ari_grupo_x_topico": round(ari, 3), "ari_grupo_x_topico_media_sementes": round(ari_base, 3),
       "topicos": [{"topico": k + 1, "termos": termos[k], "n_proj": int((dom == k).sum()), "bolsistas": int(n_bols[dom == k].sum())} for k in range(K)],
       "tabela": {"grupos": gs, "matriz": tab.tolist(), "par": {str(g): k + 1 for g, k in par.items()}},
       "projetos": projetos, "frentes": frentes_out, "sensibilidade_frentes": sens,
       "cauda": {"projetos": int(len(cauda)), "bolsistas": int(n_bols[cauda].sum()), "em_frentes_projetos": int(len(frente_de)),
                 "em_frentes_bolsistas": int(sum(n_bols[i] for i in frente_de))}}
json.dump(out, open(CUR / "lda_projetos_2026-09.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
with open(CUR / "lda_projeto_topico_2026-09.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["projeto", "bolsistas", "grupo_consenso", "topico", "peso", "topico_dominante", "nucleo"])
    for p in projetos:
        for k, x in enumerate(p["theta"], 1):
            w.writerow([p["projeto"], p["n"], p["grupo"], k, x, int(k == p["topico"]), int(p["nucleo"])])
with open(CUR / "frentes_cauda_2026-09.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["projeto", "bolsistas", "frente", "com_texto_de_chamada"])
    for i in cauda:
        w.writerow([corpus[i]["projeto"], int(n_bols[i]), frente_de.get(int(i), ""), int(len(corpus[i]["texto"]) > 300)])

print("LDA: K", K, "vocabulário", len(vocab), "semente", semente, "ARI entre sementes", out["estabilidade_ari_entre_sementes"])
print("grupo x tópico: ARI", round(ari, 3), "(média das sementes", round(ari_base, 3), "); núcleo", sum(p["nucleo"] for p in projetos), "de", len(projetos))
print(tab)
for t in out["topicos"]:
    print(t["topico"], t["n_proj"], t["bolsistas"], ", ".join(t["termos"][:9]))
print("frentes", sens, out["cauda"])
for f in frentes_out:
    print(f["frente"], f["n_projetos"], f["bolsistas"], f["semelhanca_minima"], f["so_titulo"], ", ".join(f["termos"][:6]), "|", " / ".join(corpus[i]["projeto"][:38] for i in f["projetos"]))
