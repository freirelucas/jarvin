"""Indice local de documentos em SQLite FTS5 (ordenacao BM25). Sem dependencias externas.

Indexa .txt e .md. PDF e DOCX ficam para a fase 1 (extrair texto antes de indexar).
O indice fica em $JARVIN_DADOS/corpus.sqlite e nunca sai da maquina.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

EXTENSOES = {".txt", ".md"}


def _conectar(caminho_indice: Path) -> sqlite3.Connection:
    caminho_indice.parent.mkdir(parents=True, exist_ok=True)
    conexao = sqlite3.connect(caminho_indice)
    conexao.execute(
        "CREATE VIRTUAL TABLE IF NOT EXISTS docs USING fts5(caminho UNINDEXED, titulo, texto, tokenize='unicode61 remove_diacritics 2')"
    )
    return conexao


def indexar(pasta: Path, caminho_indice: Path) -> int:
    conexao = _conectar(caminho_indice)
    total = 0
    with conexao:
        for arquivo in sorted(Path(pasta).rglob("*")):
            if arquivo.suffix.lower() not in EXTENSOES or not arquivo.is_file():
                continue
            texto = arquivo.read_text(encoding="utf-8", errors="replace")
            conexao.execute("DELETE FROM docs WHERE caminho = ?", (str(arquivo),))
            conexao.execute("INSERT INTO docs VALUES (?, ?, ?)", (str(arquivo), arquivo.stem, texto))
            total += 1
    conexao.close()
    return total


def buscar(consulta: str, caminho_indice: Path, limite: int = 10) -> list[dict]:
    if not caminho_indice.exists():
        return []
    conexao = _conectar(caminho_indice)
    linhas = conexao.execute(
        "SELECT caminho, titulo, snippet(docs, 2, '[', ']', ' ... ', 24), bm25(docs) "
        "FROM docs WHERE docs MATCH ? ORDER BY bm25(docs) LIMIT ?",
        (consulta, limite),
    ).fetchall()
    conexao.close()
    return [{"caminho": c, "titulo": t, "trecho": s, "pontuacao_bm25": round(p, 3)} for c, t, s, p in linhas]
