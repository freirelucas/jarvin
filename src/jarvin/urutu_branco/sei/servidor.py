"""Conector SEI (Sistema Eletronico de Informacoes).

Estado: esboco. A via de acesso sera decidida na fase 0 (docs/06-roteiro.md):
  1. API REST do modulo mod-wssei (a mesma do aplicativo movel), com login do usuario;
  2. leitura da interface web (raspagem) com sessao do usuario, como alternativa.

Rode `jarvin sei sondar` para verificar se o mod-wssei responde no SEI do Ipea.

Regras deste conector:
  * documento restrito ou sigiloso: sem JARVIN_PERMITIR_RESTRITOS=1 o sensor
    devolve apenas metadados (numero, tipo, data), nunca o texto;
  * efetores so criam minuta de documento; assinar, tramitar e concluir
    processo ficam fora do escopo.
"""

from __future__ import annotations

from jarvin.nucleo.conector import NaoImplementado, ServidorConector

conector = ServidorConector("urutu-sei")

PENDENTE = "Conector SEI em esboco: via de acesso a definir na fase 0 (docs/06-roteiro.md)."


@conector.sensor
def processos_recebidos(unidade: str = "", limite: int = 50) -> dict:
    """Lista processos recebidos (abertos) na unidade informada ou na unidade padrao do usuario."""
    raise NaoImplementado(PENDENTE)


@conector.sensor
def consultar_processo(numero_processo: str) -> dict:
    """Devolve dados do processo: tipo, especificacao, interessados, andamentos recentes e arvore de documentos."""
    raise NaoImplementado(PENDENTE)


@conector.sensor
def ler_documento(numero_documento: str) -> dict:
    """Devolve o texto de um documento SEI. Documento restrito ou sigiloso devolve so metadados, salvo autorizacao local."""
    raise NaoImplementado(PENDENTE)


@conector.sensor
def pesquisar(termos: str, limite: int = 20) -> dict:
    """Pesquisa processos e documentos por palavras-chave."""
    raise NaoImplementado(PENDENTE)


@conector.efetor
def incluir_minuta_documento(numero_processo: str, tipo_documento: str, texto: str) -> dict:
    """Inclui no processo um documento interno em minuta, sem assinatura."""
    raise NaoImplementado(PENDENTE)


@conector.efetor
def gerar_documento(numero_processo: str, tipo_documento: str, modelo: str = "") -> dict:
    """Gera no processo um documento interno vazio, do tipo informado, a partir de um modelo do SEI se houver. Não assina."""
    raise NaoImplementado(PENDENTE)


@conector.efetor
def escrever_texto(numero_documento: str, texto: str, modo: str = "substituir") -> dict:
    """Escreve o texto (substituir ou acrescentar) em documento que ainda esteja em minuta, sem assinatura."""
    raise NaoImplementado(PENDENTE)


@conector.efetor
def registrar_anotacao(numero_processo: str, texto: str) -> dict:
    """Registra anotacao (post-it) no processo, visivel para a unidade."""
    raise NaoImplementado(PENDENTE)


if __name__ == "__main__":
    conector.rodar()
