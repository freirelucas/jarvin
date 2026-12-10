---
description: Resumo do estado — processos recebidos no SEI, minutas pendentes e eventos do vigia
agent: jarvin
---
Faça um resumo curto do meu estado de trabalho:

1. Chame `urutu-sei_sensor_processos_recebidos`. Se responder `nao_implementado`, diga isso em uma linha.
2. Leia os eventos recentes do vigia em `$JARVIN_DADOS/eventos.jsonl` (últimas 24 horas), se o arquivo existir.
3. Liste minutas em estado `proposta` ou `aprovada` com `jarvin minutas listar`.

Formato: três blocos curtos (SEI, vigia, minutas), cada item com a fonte. Sem recomendações não pedidas.
