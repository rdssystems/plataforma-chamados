# Sinal de comunicação do agente

O contrato de entrada permanece igual. A central em `/inframonitor/alertas/` aceita GET autenticado, com filtros `servidor` e `estado` (todos, abertos ou resolvidos). O envio ao Discord é uma saída HTTPS do serviço de alertas sem endpoint público de configuração. Apenas o nome do servidor e do recurso, a condição, o horário e a duração quando aplicável seguem para o canal.

A rota implementada é `POST /api/v1/agents/heartbeat/`. Use HTTPS com certificado validado, `Authorization: Bearer <token>` e `Content-Type: application/json`. O servidor é determinado pela credencial. A API não recebe um ID de servidor nem aceita a sessão web como autenticação.

Exemplo de formato, com data ilustrativa. Gere um UUID novo a cada sinal, use o instante real em UTC e preserve ambos em reenvios.

```json
{
  "event_id": "6d526bb9-0e1f-45fd-9dbb-558331a0e618",
  "sent_at": "2026-12-16T18:00:00Z"
}
```

- Intervalo previsto de 60 segundos. Corpo de até 2.048 bytes com exatamente os dois campos acima. A data deve usar UTC com `Z` ou `+00:00`. A API aceita até 24 horas de atraso e 30 segundos de adiantamento.
- `200` com `{"ok":true,"novo":true}` indica registro. O mesmo evento recebido novamente dentro da janela retorna `novo: false`. O reenvio não renova a comunicação. Dados antigos não fazem o relógio do painel retroceder. O instante usado nunca ultrapassa a hora de recepção.
- A cada novo sinal, o sistema expurga os eventos desse agente com mais de 24 horas de idade. Agentes inativos podem conservar os últimos registros até uma limpeza posterior. A data mais recente permanece no cadastro do agente.
- Erros possíveis incluem `400` para conteúdo inválido, `401` para token inválido ou revogado, `403` para transporte recusado, `405` para método incorreto, `409` para UUID repetido com outro horário, `413` para excesso de tamanho, `415` para tipo de conteúdo incorreto e `429` para excesso de requisições.
- Limites locais por processo de 120 requisições por origem e 20 por agente a cada minuto. Revisar a origem observada atrás do proxy antes da implantação. Usar fila limitada e novas tentativas espaçadas no coletor futuro.

Métricas e inventário do host local seguem por volume privado, sem rota HTTP de gravação. Cada evento possui os mesmos campos de identificação e horário e acrescenta `metricas`, validado por `infra/telemetria.py`. A amostra tem limite de 64 KiB. A ingestão só considera eventos a partir da emissão da credencial ativa. A API de backups continua planejada.
