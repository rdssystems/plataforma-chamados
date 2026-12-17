# Backup da integração

Preservar os incidentes, eventos de entrega e notificações na cópia do PostgreSQL. Restaurar com o serviço de alertas parado e conferir envios pendentes antes de reativá-lo. A URL de envio fica no volume privado `infra_discord` e deve ser provisionada separadamente. O verificador externo tem seu próprio arquivo de estado. Não há alteração nas rotinas de backup existentes.

Os servidores, vínculos, histórico e registros dos agentes estão no banco compartilhado da Gestão de Chamados. Incluí-los na cópia consistente desse banco e incluir a mídia da plataforma no plano de recuperação. Os arquivos privados dos agentes devem ficar fora do repositório e da mídia pública.

Em desenvolvimento SQLite, usar uma cópia consistente pela API de backup do SQLite e validar a integridade antes de aplicar migrações. Em PostgreSQL, conferir os procedimentos existentes de dump e restauração antes de alterar a rotina. Testar o retorno em ambiente isolado, validar os vínculos, o acesso aos chamados e a situação das credenciais. Uma cópia antiga pode reativar um token revogado posteriormente. Revisar e renovar as credenciais afetadas antes de reabrir a ingestão.

A implantação atual não executa backups nem interfere em cron, pg_dump, Restic ou Rclone. A existência desses processos no ZimaOS ainda precisa ser confirmada. Em fase posterior, registrar execução, integridade e teste de restauração separadamente, por plataforma e destino.
