"""Condutor do navegador para a ficha de frequencia do SouGov (Playwright, modo assincrono).

Login: a pessoa entra uma vez com `jarvin sougov entrar`, numa janela visivel, pelo gov.br.
A sessao fica num perfil de navegador em $JARVIN_DADOS/navegador/sougov. O Jarvin nunca
recebe nem digita senha. Se a sessao vencer, o condutor para e pede novo login.

Seletores e comportamentos marcados "observado" foram vistos em uso real da tela (dezembro
de 2026). Os marcados "hipotese" precisam ser calibrados na fase 0 com `jarvin sougov inspecionar`.

Particularidades observadas do SouGov:
  * depois de qualquer navegacao (voltar, salvar, abrir ocorrencia) a pagina volta ao mes
    corrente, mesmo que o seletor mostre outro mes: reselecionar o mes antes de cada passo
    e conferir pelo dia da semana ("Dia 07 - segunda-feira");
  * escolher opcao de <select> por clique nao registra; usar selectedIndex e disparar
    os eventos input e change, depois esperar cerca de 3 segundos;
  * "Gerenciar Ocorrencias por Periodo" so habilita datas do mes corrente: nao usar;
  * "Informar Ocorrencia" responde "Nao existem ocorrencias compativeis com a data
    informada!" enquanto a ocorrencia de origem estiver ativa: inativar antes;
  * o botao "Excluir" apaga o registro: nunca usar.
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from typing import Protocol

from .regras import NOMES_DIA, DiaFicha, rotulo_mes

URL_FICHA = "https://sougov.sigepe.gov.br/sougov/FichaFrequencia"  # observado

SELETORES = {
    "linha_dia": ".registro-rotulo",                       # observado
    "motivo_inativacao": "#TextArea_Motivo",               # observado
    "botao_inativar": "#btnDestivar",                      # observado (grafia do próprio SouGov)
    "lista_ocorrencia": "#dropOcorrencia",                 # observado
    "justificativa": "#TextArea_Justificativa",            # observado
    "botao_salvar": "#btnSalvar",                          # observado
    "botao_informar": "text=Informar Ocorrência",          # observado (texto do botão)
    "expandir_dia": "xpath=following::*[self::button or self::a or self::i][1]",  # hipótese
}

MENSAGENS = {
    "inativada": "Ocorrência desativada com sucesso!",     # observado
    "incluida": "Ocorrência incluída com sucesso!",        # observado
    "incompativel": "Não existem ocorrências compatíveis com a data informada!",  # observado
}

PROIBIDOS = ("excluir", "btnexcluir")


class SessaoVencida(RuntimeError):
    pass


class ErroFicha(RuntimeError):
    pass


class Ficha(Protocol):
    async def ler_mes(self, mes: int, ano: int) -> list[DiaFicha]: ...
    async def inativar(self, dia: date, codigo: str, motivo: str) -> str: ...
    async def informar(self, dia: date, codigo: str, justificativa: str) -> str: ...
    async def fechar(self) -> None: ...


def _conferir_seletor(seletor: str) -> str:
    if any(p in seletor.lower() for p in PROIBIDOS):
        raise ErroFicha(f"seletor proibido (Excluir apaga o registro): {seletor}")
    return seletor


def perfil_navegador(dados: Path) -> Path:
    caminho = dados / "navegador" / "sougov"
    caminho.mkdir(parents=True, exist_ok=True)
    return caminho


class FichaSouGov:
    """Implementacao real com Playwright. Exige `uv sync --extra web` e `playwright install chromium`."""

    def __init__(self, dados: Path, visivel: bool = True):
        self.dados = dados
        self.visivel = visivel
        self._pw = None
        self._contexto = None
        self.pagina = None

    async def abrir(self) -> "FichaSouGov":
        from playwright.async_api import async_playwright  # dependência opcional

        self._pw = await async_playwright().start()
        self._contexto = await self._pw.chromium.launch_persistent_context(
            str(perfil_navegador(self.dados)), headless=not self.visivel
        )
        self.pagina = self._contexto.pages[0] if self._contexto.pages else await self._contexto.new_page()
        await self.pagina.goto(URL_FICHA)
        await self.pagina.wait_for_load_state("networkidle")
        if "sso.acesso.gov.br" in self.pagina.url or "login" in self.pagina.url.lower():
            raise SessaoVencida("Sessão do SouGov vencida. Rode: jarvin sougov entrar")
        return self

    async def fechar(self) -> None:
        if self._contexto:
            await self._contexto.close()
        if self._pw:
            await self._pw.stop()

    # ------------------------------------------------------------- navegação
    async def selecionar_mes(self, mes: int, ano: int) -> None:
        rotulo = rotulo_mes(mes, ano)
        achou = await self.pagina.evaluate(
            """(rotulo) => {
                const s = document.querySelector('select');
                if (!s) return false;
                const i = [...s.options].findIndex(o => o.text.trim() === rotulo);
                if (i < 0) return false;
                s.selectedIndex = i;
                s.dispatchEvent(new Event('input', {bubbles: true}));
                s.dispatchEvent(new Event('change', {bubbles: true}));
                return true;
            }""",
            rotulo,
        )
        if not achou:
            raise ErroFicha(f"mês '{rotulo}' não encontrado no seletor")
        await self.pagina.wait_for_timeout(3000)
        await self._conferir_mes(mes, ano)

    async def _conferir_mes(self, mes: int, ano: int) -> None:
        """Confere pelo dia da semana do dia 1, porque o seletor pode mostrar um mês e a ficha outro."""
        primeiro = date(ano, mes, 1)
        esperado = f"Dia 01 - {NOMES_DIA[primeiro.weekday()]}"
        rotulos = await self.pagina.locator(SELETORES["linha_dia"]).all_inner_texts()
        if not any(esperado in r for r in rotulos):
            raise ErroFicha(f"a ficha exibida não é {rotulo_mes(mes, ano)} (esperado '{esperado}')")

    async def _abrir_dia(self, dia: date) -> None:
        await self.selecionar_mes(dia.month, dia.year)
        linha = self.pagina.locator(SELETORES["linha_dia"], has_text=f"Dia {dia.day:02d} -")
        await linha.scroll_into_view_if_needed()
        await linha.locator(SELETORES["expandir_dia"]).click()  # hipótese: calibrar
        await self.pagina.wait_for_timeout(1000)

    async def _conferir_data_na_tela(self, dia: date) -> None:
        if dia.strftime("%d/%m/%Y") not in await self.pagina.inner_text("body"):
            raise ErroFicha(f"a tela de ocorrência não mostra {dia:%d/%m/%Y}; nada foi salvo")

    async def _clicar(self, chave: str) -> None:
        await self.pagina.click(_conferir_seletor(SELETORES[chave]))

    async def _esperar_mensagem(self, chave: str) -> str:
        try:
            await self.pagina.get_by_text(MENSAGENS[chave]).wait_for(timeout=15000)
        except Exception as erro:
            corpo = await self.pagina.inner_text("body")
            if MENSAGENS["incompativel"] in corpo:
                raise ErroFicha(MENSAGENS["incompativel"]) from erro
            raise ErroFicha(f"mensagem esperada não apareceu: {MENSAGENS[chave]}") from erro
        return MENSAGENS[chave]

    # ------------------------------------------------------------- leitura
    async def ler_mes(self, mes: int, ano: int) -> list[DiaFicha]:
        """Hipótese de leitura: cada linha de dia traz o rótulo e, no bloco seguinte,
        os códigos de ocorrência ativos. Calibrar com `jarvin sougov inspecionar`."""
        await self.selecionar_mes(mes, ano)
        dias = []
        for linha in await self.pagina.locator(SELETORES["linha_dia"]).all():
            rotulo = (await linha.inner_text()).strip()
            m = re.search(r"Dia (\d{2})", rotulo)
            if not m:
                continue
            bloco = await linha.locator("xpath=..").inner_text()  # hipótese
            codigos = re.findall(r"\b(1\d{3})\b", bloco)
            dias.append(DiaFicha(date(ano, mes, int(m.group(1))), rotulo, codigos))
        return dias

    # ------------------------------------------------------------- escrita
    async def inativar(self, dia: date, codigo: str, motivo: str) -> str:
        await self._abrir_dia(dia)
        await self.pagina.get_by_text(re.compile(rf"\b{codigo}\b")).first.click()
        await self._conferir_data_na_tela(dia)
        await self.pagina.fill(SELETORES["motivo_inativacao"], motivo)
        await self._clicar("botao_inativar")
        return await self._esperar_mensagem("inativada")

    async def informar(self, dia: date, codigo: str, justificativa: str) -> str:
        await self._abrir_dia(dia)
        await self._clicar("botao_informar")
        await self._conferir_data_na_tela(dia)
        escolheu = await self.pagina.evaluate(
            """([seletor, codigo]) => {
                const s = document.querySelector(seletor);
                if (!s) return false;
                const i = [...s.options].findIndex(o => o.text.trim().startsWith(codigo));
                if (i < 0) return false;
                s.selectedIndex = i;
                s.dispatchEvent(new Event('input', {bubbles: true}));
                s.dispatchEvent(new Event('change', {bubbles: true}));
                return true;
            }""",
            [SELETORES["lista_ocorrencia"], codigo],
        )
        if not escolheu:
            corpo = await self.pagina.inner_text("body")
            if MENSAGENS["incompativel"] in corpo:
                raise ErroFicha(MENSAGENS["incompativel"])
            raise ErroFicha(f"ocorrência {codigo} não está na lista")
        await self.pagina.fill(SELETORES["justificativa"], justificativa)
        await self._clicar("botao_salvar")
        return await self._esperar_mensagem("incluida")
