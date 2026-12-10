---
name: sougov-frequencia
description: Lançar ocorrências na ficha de frequência do SouGov segundo um padrão informado pela pessoa (dias da semana, ocorrência de origem e de destino, texto). O operador faz os lançamentos e avisa quando a ficha estiver pronta para a pessoa assinar. Usar quando pedirem para lançar ou ajustar o ponto.
---

# Frequência no SouGov por padrão

1. **Padrão.** Se não houver `$JARVIN_DADOS/padrao_frequencia.toml`, pedir à pessoa os quatro campos (dias da semana, ocorrência de origem, ocorrência de destino, texto) e sugerir gravá-los nesse arquivo, fora do repositório. Nunca supor um padrão.
2. **Mês.** Por padrão, o anterior ao corrente; confirmar se houver dúvida.
3. **Plano.** `sensor_plano_frequencia(mes, ano)`. Sessão vencida: pedir `jarvin sougov entrar`.
4. **Mostrar** em duas listas curtas: datas a lançar; datas puladas com o motivo. Perguntar se alguma data deve sair.
5. **Minuta.** `efetor_propor_aplicar_padrao_frequencia(mes, ano, datas=<lista final>, justificativa=...)`; informar o `minuta_id` e o comando `jarvin minutas aprovar <id>`.
6. **Lançar.** Depois da aprovação, `efetor_executar(minuta_id)`. A janela do navegador abre.
7. **Avisar.** Relatar pedidas, feitas e conferidas, e repetir o aviso do resultado: a ficha está pronta para a pessoa conferir e assinar no SouGov. O Jarvin não assina.

Nunca: usar "Excluir"; mexer em data fora da lista aprovada; assinar ou homologar a ficha.
