"""Categoriza os projetos da relação de bolsistas por objeto, com processamento de linguagem natural.

Etapas: texto = título (repetido 3 vezes) + trechos próprios da chamada de bolsa (sem texto padrão);
normalização (minúsculas, sem acento, sem números); retirada de palavras vazias do português e de termos
administrativos das chamadas; TF-IDF de unigramas e bigramas (min_df=2, max_df=0,4, tf sublinear);
agrupamento por consenso: 175 partições de Ward (LSA com 10, 15, 20, 25 e 30 dimensões x 5 sementes x
7 números de grupos, de 4 a 10) viram uma matriz de coassociação (fração de partições em que dois projetos
ficam juntos); sobre 1 - coassociação, agrupamento hierárquico por ligação média, que gera o dendrograma;
corte no menor número de grupos (entre 4 e 10) em que todo grupo tem coesão de pelo menos 0,5, isto é,
seus pares de projetos ficam juntos em pelo menos metade das partições de base. Verificações: silhueta (cosseno, LSA 15)
e concordância (índice de Rand ajustado) entre o consenso e as partições de base.
Saída: dados/curados/categorias_projetos_2026-09.json
"""
import json, re, unicodedata
from pathlib import Path
import numpy as np
from scipy.cluster.hierarchy import linkage, fcluster, dendrogram
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import silhouette_score, adjusted_rand_score
from sklearn.preprocessing import normalize

R = Path(__file__).resolve().parent.parent
SEED = 7
STOP_PT = """a ao aos aquela aquelas aquele aqueles aquilo as ate com como da das de dela delas dele deles depois do dos e ela elas ele eles em entre era eram essa essas esse esses esta estas este estes eu foi foram ha isso isto ja la lhe lhes mais mas me mesmo meu minha muito na nas nem no nos nossa nosso num numa o os ou para pela pelas pelo pelos por qual quando que quem se sem ser seu seus sua suas tambem te tem ter um uma umas uns voce sobre sob apos bem cada todo toda todos todas outro outra outros outras seja sao esta estao sendo sido serao sera pode podem deve devem forma meio partir assim ainda alem desde onde enquanto tanto quanto qualquer quaisquer""".split()
STOP_ADM = """ipea pesquisa pesquisas projeto projetos bolsa bolsas bolsista bolsistas chamada publica publicas publico candidato candidata candidatos pessoa pessoas atividade atividades desenvolvimento desenvolver realizar elaboracao apoio analise analises estudo estudos dados trabalho conhecimento conhecimentos experiencia experiencias desejavel possuir requisitos requisito graduacao mestrado doutorado titulo curso area areas ano anos mes meses nivel tecnico tecnica tecnicas metodos metodologia metodologias resultados resultado esperados objetivo objetivos produtos produto relatorio relatorios nota notas assistente auxiliar pleno senior junior iniciante doutor diretoria coordenacao instituto aplicada economica brasil brasileiro brasileira brasileiros brasileiras nacional nacionais federal politica politicas publicos governo programa programas plano
dominio programacao linguagem python stata matlab julia excel software softwares pacote pacotes ingles espanhol leitura escrita
habilidade habilidades capacidade disponibilidade presencial presencialmente remoto horas semanais dedicacao comprovada comprovar
declaracao instituicao pesquisador conduziu formacao formado graduado graduada mestre doutora especialista especializacao
vaga vagas selecao selecionado selecionada informacoes adicionais rio janeiro brasilia sede instalacoes coordenador coordenadora
preferencialmente obrigatorio obrigatorios desejaveis conhecimento minimo maximo dois tres quatro cinco seis economia economicas
sociais ciencias ciencia sociologia administracao estatistica engenharia computacao""".split()
STOP = set(STOP_PT + STOP_ADM)

def norm(s):
    s = unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z ]+", " ", s)
    return " ".join(w for w in s.split() if len(w) > 2 and w not in STOP)

corpus = json.load(open(R / "dados/curados/corpus_projetos_2026-09.json", encoding="utf-8"))
docs = [norm((c["projeto"] + " ") * 3 + c["texto"]) for c in corpus]
vec = TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_df=0.4, sublinear_tf=True)
X = vec.fit_transform(docs)
terms = np.array(vec.get_feature_names_out())
DIM = 15
svd = TruncatedSVD(n_components=DIM, random_state=SEED)
Z = normalize(svd.fit_transform(X))
from scipy.spatial.distance import squareform
n = X.shape[0]
C = np.zeros((n, n)); base = []
for dd in (10, 15, 20, 25, 30):
    for sd in range(5):
        Zd = normalize(TruncatedSVD(n_components=dd, random_state=sd).fit_transform(X))
        Ld = linkage(Zd, method="ward")
        for kk in range(4, 11):
            lb = fcluster(Ld, kk, "maxclust"); base.append(lb)
            C += (lb[:, None] == lb[None, :])
C /= len(base)
D = 1 - C; np.fill_diagonal(D, 0)
L = linkage(squareform(D, checks=False), method="average")
h = L[:, 2]
salto = {k: float(h[-k + 1] - h[-k]) for k in range(3, 11)}
def coes_k(k):
    lb = fcluster(L, k, "maxclust")
    return [float(C[np.ix_(lb == g, lb == g)].mean()) for g in sorted(set(lb))]
coes_min = {k: round(min(coes_k(k)), 3) for k in range(3, 11)}
k_best = min(k for k in range(4, 11) if coes_min[k] >= 0.5)
lab = fcluster(L, k_best, "maxclust")
corte = float((L[-k_best, 2] + L[-k_best + 1, 2]) / 2)
sil = {k: float(silhouette_score(Z, fcluster(L, k, "maxclust"), metric="cosine")) for k in range(3, 11)}
sil_coassoc = {k: float(silhouette_score(D, fcluster(L, k, "maxclust"), metric="precomputed")) for k in range(3, 11)}
ari_base = [adjusted_rand_score(lab, b) for b in base]
ari = {"media": round(float(np.mean(ari_base)), 3), "mediana": round(float(np.median(ari_base)), 3)}
coesao = {}
for g in set(lab):
    m = lab == g
    coesao[int(g)] = round(float(C[np.ix_(m, m)].mean()), 3)
sens = {}
# termos que distinguem cada grupo: média TF-IDF no grupo menos média fora
Xd = X.toarray()
grupos = []
for g in sorted(set(lab)):
    m = lab == g
    diff = Xd[m].mean(0) - Xd[~m].mean(0)
    top = terms[np.argsort(-diff)[:12]].tolist()
    cen = Z[m].mean(0)
    rep = np.argsort(-(Z[m] @ cen))[:3]
    idx = np.where(m)[0]
    grupos.append({"g": int(g), "n_proj": int(m.sum()), "termos": top, "representativos": [corpus[idx[i]]["projeto"] for i in rep]})
d = dendrogram(L, no_plot=True, labels=list(range(len(corpus))))
out = {
    "parametros": {"titulo_peso": 3, "ngram": [1, 2], "min_df": 2, "max_df": 0.4, "sublinear_tf": True, "lsa_dim": DIM,
                   "metodo": "consenso de Ward; ligação média sobre 1 - coassociação", "criterio_corte": "menor número de grupos (4 a 10) com coesão mínima de 0,5 em todos os grupos", "silhueta_metrica": "cosseno", "k_testados": [3, 10], "semente": SEED,
                   "vocabulario": int(len(terms)), "variancia_lsa": float(svd.explained_variance_ratio_.sum()), "lsa_dims_consenso": [10, 15, 20, 25, 30], "sementes": 5, "k_base": [4, 10],
                   "palavras_vazias_adm": sorted(STOP_ADM)},
    "silhueta": sil, "silhueta_coassoc": sil_coassoc, "coesao_minima": coes_min, "salto": salto, "estabilidade_ari": ari, "coesao": coesao, "n_particoes": len(base), "k": k_best, "corte": corte,
    "projetos": [{"i": i, "projeto": c["projeto"], "grupo": int(lab[i]), "n": c["n"], "com_texto": len(c["texto"]) > 300,
                  "fonte_texto": c["fonte_texto"]} for i, c in enumerate(corpus)],
    "grupos": grupos,
    "dendrograma": {"icoord": d["icoord"], "dcoord": d["dcoord"], "folhas": d["leaves"]},
}
json.dump(out, open(R / "dados/curados/categorias_projetos_2026-09.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("vocabulário", len(terms), "variância LSA", round(svd.explained_variance_ratio_.sum(), 3))
print("salto", {k: round(v, 3) for k, v in salto.items()}, "k =", k_best, "ARI", ari, "coesão", coesao)
print("silhueta coassoc", {k: round(v, 3) for k, v in sil_coassoc.items()})
for g in grupos:
    print(g["g"], g["n_proj"], ", ".join(g["termos"][:10]), "|", " / ".join(x[:40] for x in g["representativos"]))
