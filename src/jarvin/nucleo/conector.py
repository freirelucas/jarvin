"""Contrato de conector: sensores (leitura) e efetores (escrita sob aprovacao).

Uso:

    conector = ServidorConector("sei")

    @conector.sensor
    def processos_recebidos(unidade: str = "") -> dict:
        "Lista processos recebidos na unidade."
        ...

    @conector.efetor
    def incluir_minuta_documento(processo: str, tipo: str, texto: str) -> dict:
        "Inclui documento em minuta (sem assinar) no processo."
        ...

Ferramentas MCP geradas para o modelo:
    sensor_processos_recebidos(unidade)
    efetor_propor_incluir_minuta_documento(processo, tipo, texto, justificativa)
    efetor_executar(minuta_id)        <- recusa se a minuta nao estiver aprovada
    efetor_consultar_minuta(minuta_id)

Regras impostas aqui, e verificadas em tests/:
  * nome de toda ferramenta comeca com sensor_ ou efetor_;
  * parametros de ferramenta sao tipos simples (str, int, float, bool), sem
    modelos aninhados, para o esquema JSON nao ter $ref/$defs (o provedor
    DeepSeek no OpenCode falha com esses esquemas);
  * todo sensor e todo efetor registra na auditoria;
  * efetor so executa minuta aprovada por pessoa e dentro da validade;
  * com JARVIN_SIMULACAO=1 o executor nao e chamado.
"""

from __future__ import annotations

import functools
import inspect
import typing
from collections.abc import Callable
from typing import Any

from mcp.server.fastmcp import FastMCP

from .contexto import Contexto
from .modelos import EstadoMinuta

TIPOS_SIMPLES = (str, int, float, bool)


class NaoImplementado(NotImplementedError):
    """Lancado por sensores e efetores ainda em esboco."""


def _conferir_parametros(func: Callable) -> inspect.Signature:
    """Resolve as anotacoes (inclusive as escritas como texto) e confere que sao tipos simples."""
    dicas = typing.get_type_hints(func)
    assinatura = inspect.signature(func)
    assinatura = assinatura.replace(parameters=[
        p.replace(annotation=dicas.get(p.name, p.annotation)) for p in assinatura.parameters.values()
    ])
    for p in assinatura.parameters.values():
        if p.annotation not in TIPOS_SIMPLES:
            raise TypeError(
                f"{func.__name__}: parametro '{p.name}' deve ser str, int, float ou bool "
                f"(recebido {p.annotation!r}). Esquemas planos sao exigencia do projeto."
            )
    return assinatura


async def _chamar(func: Callable, **kwargs: Any) -> Any:
    resultado = func(**kwargs)
    if inspect.isawaitable(resultado):
        resultado = await resultado
    return resultado


class ServidorConector:
    def __init__(self, nome: str, contexto: Contexto | None = None):
        self.nome = nome
        self._contexto = contexto
        self.mcp = FastMCP(f"jarvin-{nome}")
        self.sensores: dict[str, Callable] = {}
        self.executores: dict[str, Callable] = {}

    @property
    def contexto(self) -> Contexto:
        if self._contexto is None:
            self._contexto = Contexto.do_ambiente()
        return self._contexto

    # ------------------------------------------------------------------ sensores
    def sensor(self, func: Callable) -> Callable:
        _conferir_parametros(func)
        nome_ferramenta = f"sensor_{func.__name__}"

        @functools.wraps(func)
        async def envoltorio(**kwargs: Any) -> Any:
            self.contexto.auditoria.registrar("modelo", "sensor_lido", f"{self.nome}.{func.__name__}", kwargs)
            try:
                return await _chamar(func, **kwargs)
            except NaoImplementado as erro:
                return {"erro": "nao_implementado", "mensagem": str(erro)}

        self.sensores[func.__name__] = envoltorio
        self.mcp.tool(name=nome_ferramenta, description=inspect.getdoc(func) or nome_ferramenta)(envoltorio)
        return func

    # ------------------------------------------------------------------ efetores
    def efetor(self, func: Callable) -> Callable:
        assinatura = _conferir_parametros(func)
        if "justificativa" in assinatura.parameters:
            raise TypeError(f"{func.__name__}: 'justificativa' e reservado")
        if not self.executores:
            self._registrar_ferramentas_de_minuta()  # so conectores com efetor expoem estas ferramentas
        self.executores[func.__name__] = func
        conector = self

        async def propor(**kwargs: Any) -> dict[str, Any]:
            justificativa = kwargs.pop("justificativa")
            minuta = conector.contexto.minutas.propor(conector.nome, func.__name__, kwargs, justificativa)
            return {
                "minuta_id": minuta.id,
                "estado": minuta.estado.value,
                "proximo_passo": (
                    f"Pedir a pessoa usuaria que revise e rode: jarvin minutas aprovar {minuta.id}. "
                    "Depois chamar efetor_executar com este minuta_id."
                ),
            }

        parametros = list(assinatura.parameters.values()) + [
            inspect.Parameter("justificativa", inspect.Parameter.KEYWORD_ONLY, annotation=str)
        ]
        propor.__signature__ = inspect.Signature(parametros, return_annotation=dict)  # type: ignore[attr-defined]
        propor.__annotations__ = {**{p.name: p.annotation for p in parametros}, "return": dict}
        propor.__name__ = f"efetor_propor_{func.__name__}"
        descricao = (inspect.getdoc(func) or "") + (
            "\n\nNao executa nada: cria uma minuta que uma pessoa precisa aprovar. "
            "Informe em 'justificativa' por que a acao e necessaria."
        )
        self.mcp.tool(name=propor.__name__, description=descricao)(propor)
        return func

    def _registrar_ferramentas_de_minuta(self) -> None:
        conector = self

        async def efetor_executar(minuta_id: str) -> dict[str, Any]:
            """Executa uma minuta ja aprovada por pessoa. Recusa minuta proposta, rejeitada ou vencida."""
            repo = conector.contexto.minutas
            minuta = repo.obter(minuta_id)
            if minuta.conector != conector.nome:
                return {"erro": "conector_errado", "mensagem": f"minuta pertence a '{minuta.conector}'"}
            if minuta.estado != EstadoMinuta.aprovada:
                return {
                    "erro": "nao_aprovada",
                    "estado": minuta.estado.value,
                    "mensagem": f"Aguardando aprovacao humana: jarvin minutas aprovar {minuta_id}",
                }
            executor = conector.executores[minuta.efetor]
            if conector.contexto.simulacao:
                repo.concluir(minuta, EstadoMinuta.simulada,
                              {"aviso": "JARVIN_SIMULACAO=1; o sistema real nao foi tocado"})
                return {"estado": "simulada", "efetor": minuta.efetor, "parametros": minuta.parametros}
            try:
                resultado = await _chamar(executor, **minuta.parametros)
            except NaoImplementado as erro:
                repo.concluir(minuta, EstadoMinuta.falhou, {"erro": "nao_implementado", "mensagem": str(erro)})
                return {"erro": "nao_implementado", "mensagem": str(erro)}
            except Exception as erro:  # registrar qualquer falha antes de devolver
                repo.concluir(minuta, EstadoMinuta.falhou, {"erro": type(erro).__name__, "mensagem": str(erro)})
                return {"erro": type(erro).__name__, "mensagem": str(erro)}
            repo.concluir(minuta, EstadoMinuta.executada, {"resultado": resultado})
            return {"estado": "executada", "resultado": resultado}

        async def efetor_consultar_minuta(minuta_id: str) -> dict[str, Any]:
            """Mostra estado, parametros e resultado de uma minuta."""
            return conector.contexto.minutas.obter(minuta_id).model_dump(mode="json")

        self.mcp.tool(name="efetor_executar")(efetor_executar)
        self.mcp.tool(name="efetor_consultar_minuta")(efetor_consultar_minuta)

    # ------------------------------------------------------------------ execucao
    def rodar(self) -> None:
        """Sobe o servidor MCP em stdio (modo usado pelo OpenCode)."""
        self.mcp.run()
