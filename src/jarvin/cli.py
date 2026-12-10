"""Linha de comando do Jarvin.

  jarvin servidor <conector>          sobe o servidor MCP (stdio) usado pelo OpenCode
  jarvin minutas listar [--estado E]  lista minutas
  jarvin minutas ver <id>
  jarvin minutas aprovar <id>         aprovacao humana; o modelo nao tem esta ferramenta
  jarvin minutas rejeitar <id> [--motivo M]
  jarvin auditoria verificar          confere a cadeia de hashes do registro
  jarvin sei sondar <url_base>        fase 0: o mod-wssei responde?
  jarvin corpus indexar <pasta>       indexa .txt/.md para a busca local
  jarvin vigia rodar [--config vigia.toml] [--uma-vez]
  jarvin sougov entrar                abre janela para a pessoa entrar no SouGov pelo gov.br
  jarvin sougov inspecionar --mes M --ano A   grava o HTML da ficha em $JARVIN_DADOS (calibrar seletores)
"""

from __future__ import annotations

import argparse
import getpass
import importlib
import json
import sys
from pathlib import Path

from jarvin.nucleo.contexto import Contexto
from jarvin.nucleo.modelos import EstadoMinuta

from jarvin.registro import MODULOS

CONECTORES = list(MODULOS)


def _servidor(nome: str) -> None:
    importlib.import_module(MODULOS[nome]).conector.rodar()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="jarvin")
    sub = p.add_subparsers(dest="grupo", required=True)

    s = sub.add_parser("servidor")
    s.add_argument("conector", choices=CONECTORES)

    m = sub.add_parser("minutas")
    msub = m.add_subparsers(dest="acao", required=True)
    ml = msub.add_parser("listar")
    ml.add_argument("--estado", choices=[e.value for e in EstadoMinuta])
    for nome in ("ver", "aprovar", "rejeitar"):
        x = msub.add_parser(nome)
        x.add_argument("id")
        if nome == "rejeitar":
            x.add_argument("--motivo", default="")

    a = sub.add_parser("auditoria")
    a.add_argument("acao", choices=["verificar"])

    sei = sub.add_parser("sei")
    sei.add_argument("acao", choices=["sondar"])
    sei.add_argument("url_base")

    c = sub.add_parser("corpus")
    c.add_argument("acao", choices=["indexar"])
    c.add_argument("pasta")

    v = sub.add_parser("vigia")
    v.add_argument("acao", choices=["rodar"])
    v.add_argument("--config", default="vigia.toml")
    v.add_argument("--uma-vez", action="store_true")

    sg = sub.add_parser("sougov")
    sg.add_argument("acao", choices=["entrar", "inspecionar"])
    sg.add_argument("--mes", type=int)
    sg.add_argument("--ano", type=int)

    args = p.parse_args(argv)

    if args.grupo == "servidor":
        _servidor(args.conector)
        return 0

    ctx = Contexto.do_ambiente()

    if args.grupo == "minutas":
        repo = ctx.minutas
        if args.acao == "listar":
            estado = EstadoMinuta(args.estado) if args.estado else None
            for mi in repo.listar(estado):
                print(f"{mi.id}  {mi.estado.value:10}  {mi.conector}.{mi.efetor}  {mi.justificativa[:60]}")
        elif args.acao == "ver":
            print(repo.obter(args.id).model_dump_json(indent=2))
        elif args.acao == "aprovar":
            mi = repo.obter(args.id)
            print(mi.model_dump_json(indent=2))
            if input("Aprovar esta minuta? Digite 'sim': ").strip().lower() != "sim":
                print("Nada feito.")
                return 1
            repo.aprovar(args.id, por=getpass.getuser())
            print("Aprovada. A execucao acontece quando o modelo chamar efetor_executar.")
        elif args.acao == "rejeitar":
            repo.rejeitar(args.id, por=getpass.getuser(), motivo=args.motivo)
            print("Rejeitada.")
        return 0

    if args.grupo == "auditoria":
        ok, linha = ctx.auditoria.verificar()
        print("Cadeia integra." if ok else f"Cadeia quebrada na linha {linha}.")
        return 0 if ok else 2

    if args.grupo == "sei":
        from jarvin.urutu_branco.sei.sondagem import interpretar, sondar
        resultados = sondar(args.url_base)
        print(json.dumps(resultados, indent=2, ensure_ascii=False))
        print(interpretar(resultados))
        return 0

    if args.grupo == "corpus":
        from jarvin.riobaldo.literatura.corpus import indexar
        n = indexar(Path(args.pasta), ctx.dados / "corpus.sqlite")
        print(f"{n} arquivos indexados.")
        return 0

    if args.grupo == "sougov":
        import asyncio
        from jarvin.urutu_branco.sougov.navegador import URL_FICHA, FichaSouGov, perfil_navegador

        async def entrar() -> None:
            from playwright.async_api import async_playwright
            async with async_playwright() as pw:
                ctx_nav = await pw.chromium.launch_persistent_context(str(perfil_navegador(ctx.dados)), headless=False)
                pagina = ctx_nav.pages[0] if ctx_nav.pages else await ctx_nav.new_page()
                await pagina.goto(URL_FICHA)
                await asyncio.to_thread(input, "Entre no SouGov pelo gov.br nesta janela e tecle Enter aqui: ")
                await ctx_nav.close()

        async def inspecionar() -> Path:
            ficha = await FichaSouGov(ctx.dados).abrir()
            try:
                if args.mes and args.ano:
                    await ficha.selecionar_mes(args.mes, args.ano)
                destino = ctx.dados / "sougov_inspecao.html"
                destino.write_text(await ficha.pagina.content(), encoding="utf-8")
                return destino
            finally:
                await ficha.fechar()

        if args.acao == "entrar":
            asyncio.run(entrar())
            print("Sessão gravada no perfil local do navegador.")
        else:
            destino = asyncio.run(inspecionar())
            print(f"HTML gravado em {destino}. Contém dados pessoais: não versionar, não enviar para fora.")
        return 0

    if args.grupo == "vigia":
        from jarvin.vigia.agendador import Vigia, carregar_configuracao
        Vigia(carregar_configuracao(Path(args.config)), ctx).rodar(uma_vez=args.uma_vez)
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
