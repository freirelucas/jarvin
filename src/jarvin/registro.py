"""Registro dos servidores MCP do Jarvin: nome do servidor -> modulo Python.

O nome do servidor e o prefixo das ferramentas no OpenCode (ex.: urutu-sei_sensor_consultar_processo)
e a chave usada em opencode.json, no vigia e na linha de comando.
"""

MODULOS = {
    # Jarvin Urutu-Branco: funcoes administrativas
    "urutu-sei": "jarvin.urutu_branco.sei.servidor",
    "urutu-sougov": "jarvin.urutu_branco.sougov.servidor",
    "urutu-petrvs": "jarvin.urutu_branco.petrvs.servidor",
    "urutu-passagens": "jarvin.urutu_branco.passagens.servidor",
    "urutu-agendas": "jarvin.urutu_branco.agendas.servidor",
    "urutu-bolsas": "jarvin.urutu_branco.sisbolsas.servidor",
    # Jarvin Riobaldo: funcoes de pesquisa
    "riobaldo-literatura": "jarvin.riobaldo.literatura.servidor",
    "riobaldo-dados": "jarvin.riobaldo.dados_publicos.servidor",
    # Jarvin Tatarana: desenvolvimento do proprio Jarvin
    "tatarana-git": "jarvin.tatarana.git.servidor",
}

MODULOS_JARVIN = {
    "urutu": "Jarvin Urutu-Branco — funções administrativas",
    "riobaldo": "Jarvin Riobaldo — funções de pesquisa",
    "tatarana": "Jarvin Tatarana — desenvolve e melhora o Jarvin",
}
