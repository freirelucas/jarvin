"""Jarvin Riobaldo — dados públicos e fontes oficiais para a pesquisa.

Todos os sensores abaixo estão em esboço. Antes de implementar, conferir em
docs/09-catalogo-sensores-efetores.md se há código herdado em legado/.
Regra: nunca inventar endereço de API; testar e registrar a fonte na ficha.
"""

from __future__ import annotations

from jarvin.nucleo.conector import NaoImplementado, ServidorConector

conector = ServidorConector("riobaldo-dados")


def _pendente(onde: str) -> NaoImplementado:
    return NaoImplementado(f"Esboço. Ver {onde} e docs/09-catalogo-sensores-efetores.md.")


@conector.sensor
def serie_ipeadata(codigo_serie: str) -> dict:
    """Valores de uma série do Ipeadata pelo código (ex.: PRECOS12_IPCA12)."""
    raise _pendente("API OData do Ipeadata (endereço a confirmar)")


@conector.sensor
def tabela_sidra(tabela: str, variaveis: str = "", periodos: str = "last") -> dict:
    """Consulta tabela do IBGE no SIDRA."""
    raise _pendente("apisidra.ibge.gov.br")


@conector.sensor
def estrutura_siorg(orgao: str) -> dict:
    """Estrutura regimental de um órgão no SIORG e mudanças desde o último instantâneo."""
    raise _pendente("API do SIORG (endereço a confirmar)")


@conector.sensor
def compras_pncp(termos: str, ano_minimo: int = 0) -> dict:
    """Contratações públicas no Portal Nacional de Contratações Públicas por objeto."""
    raise _pendente("TED.io: scripts/pncp_busca.py e pncp_detalhe.py")


@conector.sensor
def pessoal_federal(orgao: str) -> dict:
    """Quantitativos de pessoal de um órgão (Painel Estatístico de Pessoal), sempre agregados."""
    raise _pendente("Painel Estatístico de Pessoal (fonte a confirmar)")


@conector.sensor
def planos_governo(termos: str) -> dict:
    """Itens de planos de governo de longo prazo (PPA e planos setoriais) que tratam do termo, com o trecho literal."""
    raise _pendente("pontes-diest-diset: src/planos.py e src/mapa_tematico.py")


@conector.sensor
def programas_orcamentarios(termos: str, ano: int = 0) -> dict:
    """Programas e ações orçamentárias relacionados ao termo."""
    raise _pendente("fonte a definir (SIOP ou Portal da Transparência)")


@conector.sensor
def catalogo_politicas(termos: str) -> dict:
    """Políticas públicas registradas no Catálogo de Políticas Públicas do Ipea (catalogo.ipea.gov.br)."""
    raise _pendente("catalogo.ipea.gov.br (via de acesso a levantar)")


@conector.sensor
def producao_ipea(termos: str, ano_minimo: int = 0) -> dict:
    """Obras do Repositório do Conhecimento do Ipea sobre o termo, com diretoria e ano."""
    raise _pendente("legado/pontes-diest-diset/src/harvest_repo.py")


@conector.sensor
def teds_ipea(ano_minimo: int = 0) -> dict:
    """Termos de Execução Descentralizada em que o Ipea recebe crédito (Transferegov)."""
    raise _pendente("legado/TED.io/scripts/transferegov_ted.py")


@conector.sensor
def agendas_autoridades(orgao: str, data_inicial: str = "", data_final: str = "") -> dict:
    """Compromissos públicos de autoridades no e-Agendas (dados abertos da CGU)."""
    raise _pendente("dados abertos do e-Agendas, CGU")


if __name__ == "__main__":
    conector.rodar()
