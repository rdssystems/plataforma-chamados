# ROADMAP.md — implementação incremental

Em 17/12/2026 o monitoramento do ZimaOS opera com PostgreSQL e Docker. O trabalho de alertas foi antecipado com autorização. A integração de bancos e backups permanece separada. Consulte o [registro de mudanças](CHANGELOG.md).

## Fase 0 — diagnóstico e aprovação
- [ ] Inspecionar repositório, hardware, ZimaOS, Docker, rede, PostgreSQL e scripts existentes (somente leitura).
- [x] Apresentar arquitetura, modelagem, dependências, riscos e plano de testes da integração local.
- [x] Aprovação do usuário para iniciar a etapa local. Diagnóstico do servidor adiado a pedido do usuário.

## Fase 1 — fundamentos
- [x] Django, autenticação compartilhada, permissões por servidor e migração local.
- [x] Layout, dashboard com estados vazios, cadastro de servidores e vínculo com as plataformas existentes.
- [x] API de agentes, emissão/revogação de token e heartbeat.
- [x] Testes locais, documentação e validação da configuração Compose existente.
- [ ] Validar a execução com PostgreSQL e a imagem Docker em ambiente isolado. Revisar o proxy para HTTPS antes de conectar agentes.

Aceitação: ambiente isolado sobe, login e permissões funcionam, heartbeat autenticado é persistido, token inválido é rejeitado; nenhum serviço de produção alterado.

## Fase 2 — monitoramento real
- [x] Coletor Python com fila limitada e importador com novas tentativas, testados localmente.
- [x] Implementação de CPU, memória, armazenamento, rede, sensores, energia e inventário Docker com histórico curto.
- [x] Validar métricas no host e perda de comunicação em ambiente controlado.
- [ ] Disponibilidade HTTP/TLS por destinos aprovados.
- [x] Histórico, gráficos, estados desatualizados e retenção de métricas.
Aceitação: métricas reais comparadas com ferramentas do host; perda de conexão e recuperação testadas; Docker somente leitura; SSRF e isolamento validados.

## Fase 3 — PostgreSQL e backups
- [ ] Instâncias exclusivas e compartilhadas, bancos e métricas com privilégios mínimos.
- [ ] API de eventos Bash/cron, políticas, destinos, snapshots e histórico.
- [ ] Integridade e restaurações registradas separadamente; montagem/UUID do HD.
Aceitação: testar sucesso, falha, parcial, atraso e reenvio idempotente; desligar monitor em teste e comprovar que backup continua; não alterar repositórios de produção.

## Fase 4 — alertas e operação
- [x] Regras, incidentes, deduplicação, intervalo de silêncio e recuperação das métricas disponíveis.
- [x] Central de alertas e integração com o sino e webhook Discord.
- [ ] Instalação do verificador fora do ZimaOS e teste de indisponibilidade real.
- [ ] Teste de indisponibilidade, documentação de instalação/rollback e recuperação do monitor.
Aceitação: alertas e recuperação comprovados em ambiente controlado, sem tempestade de notificações; monitoramento externo detecta ausência de heartbeat.

## Fase 5 — evolução
- [ ] Relatórios CSV/PDF, auditoria ampliada, segundo servidor e otimização.
- [ ] Avaliar administração de containers e CI/CD separadamente, mediante aprovação e revisão de segurança.
Aceitação: testes de isolamento entre servidores/departamentos, carga e restauração do monitor.

## Registro por fase
Data, status, arquivos alterados, comandos/testes e resultados, limitações, riscos, decisões, rollback e próxima etapa. Manter README.md, CHANGELOG.md, DEPLOYMENT.md, SECURITY.md, API.md e BACKUP_PROJECT.md conforme implementação. Não inventar evidências nem avançar automaticamente.
