# ARCHITECTURE.md — arquitetura proposta

## Eventos de infraestrutura · 17/12/2026

O serviço único `alertas` avalia periodicamente as últimas nove amostras. O painel e o serviço compartilham `infra.condicoes`. Para cada par de servidor e recurso o banco permite um incidente aberto. A avaliação bloqueia o cadastro durante a transação, grava transições em EventoAlerta e cria notificações individuais. A publicação no Redis ocorre após confirmação. Um aumento de gravidade pode produzir novo aviso. Duas leituras normais encerram um incidente, com exceção da retomada da coleta. O intervalo de silêncio após recuperação é de cinco minutos para a mesma gravidade ou menor.

EventoAlerta funciona também como fila de saída. O serviço reserva um evento por vez e libera a transação antes do HTTPS. Falhas temporárias usam espera crescente, limitada a cinco tentativas. Uma perda da confirmação HTTP pode causar reenvio. As tabelas de incidentes e eventos persistem independentemente da remoção das amostras antigas. Consultas de saúde do Docker não confirmam o funcionamento interno do banco ou a disponibilidade por HTTP.

## Coleta local em um único equipamento

O perfil opcional de implantação usa `compose.infra.yaml` junto com `compose.vps.yaml`. A imagem da aplicação é reutilizada pelos dois processos auxiliares. O coletor acessa somente consultas fixas GET de inventário e estatísticas no socket Unix do Docker. Embora o socket esteja montado com `:ro`, seu acesso é privilegiado. O coletor roda como usuário sem privilégios de root, sem rede IP ou credenciais do banco, com limites de CPU e memória. O servidor web e o importador ficam sem acesso ao socket.

Uma fila local em volume dedicado mantém até 60 arquivos JSON com troca atômica. O importador lê a fila sem escrita, verifica a credencial de um único servidor e valida eventos e faixas numéricas. A restrição de unicidade por agente e evento permite reprocessar a fila após reinício. Apenas um evento mais novo avança o relógio. As amostras ficam por sete dias com limpeza incremental. Essa comunicação é local ao Docker e dispensa uma API de métricas exposta na rede. O heartbeat externo continua exigindo HTTPS.

O disco mede a partição onde fica a pasta do coletor. Os contadores de CPU e rede usam uma janela de um segundo. A CPU por container compara dois ciclos e pode passar de 100% em mais de um núcleo. Sensores ausentes e lacunas não são preenchidos com valores simulados. O inventário é limitado a 100 containers. A consulta HTTP/TLS das aplicações e a agregação de longo prazo ainda não estão implementadas.

## Decisão de integração de 16/12/2026

Para a equipe atual de duas pessoas, o módulo `infra` roda na aplicação de chamados. A autenticação, as plataformas, os templates, o Bootstrap, o HTMX, o Daphne e o banco da aplicação são compartilhados. O desenho original abaixo continua como referência para as etapas posteriores. Esta decisão prevalece na primeira etapa.

- `Servidor` se relaciona com várias `Plataforma` e vários leitores de `accounts.Usuario`. O superadministrador gerencia o cadastro. Os leitores consultam apenas os servidores compartilhados. O papel de administrador de chamados por si só não dá acesso. O histórico de cadastro inclui alterações de vínculos e leitores.
- Cada servidor aceita uma credencial ativa de `Agente`. O histórico preserva emissão e revogação, com data e responsável pela revogação. A emissão acontece no terminal por um operador com acesso ao ambiente Django.
- `Sinal` registra o identificador do evento, o agente e os horários de envio e recepção. A última comunicação fica no agente. O painel usa apenas a credencial vigente e compartilha o instante de corte entre a lista e os totais. A lista cabe em memória para o inventário pequeno previsto.
- A API inicial usa Django sem pacotes adicionais. O [contrato do heartbeat](API.md) define a validação, a janela de reenvio e os limites. A aplicação web não acessa a API do Docker, bancos monitorados ou repositórios de backup.
- Antes de distribuir o coletor será preciso verificar HTTPS no proxy, o ambiente do ZimaOS, PostgreSQL e a independência do monitoramento externo. A retenção das futuras métricas ainda depende de medições. A indisponibilidade da plataforma afeta o painel, por isso o coletor e os backups precisam continuar independentes.

## Topologia informada pelo responsável

VPS e servidor designam o mesmo equipamento com ZimaOS, onde ficarão todas as plataformas. A topologia inicial prevê um único cadastro de servidor e um coletor local independente. O computador remoto continua como possível destino de backup ou ponto de verificação externa. A instalação, os sensores disponíveis, a distribuição dos bancos e a conectividade ainda precisam ser verificados.

## Componentes da proposta original
```text
Navegador -> HTTPS -> Django/Gunicorn -> PostgreSQL do monitor
                         ^
                         | API HTTPS autenticada
          +--------------+----------------+
          |                               |
Coletor ZimaOS                      Coletor remoto
 host / Docker / PostgreSQL          host / armazenamento
 scripts Bash -> eventos             eventos de backup
```
O monitor não é o motor de backup. Cron, pg_dump, Restic e Rclone operam independentemente. Monitoramento externo de heartbeat deve detectar indisponibilidade do próprio ZimaOS. O PC remoto pode receber agente após verificar seu SO e conectividade.

## Estrutura inicial
```text
config/               # settings, urls, wsgi
apps/                 # módulos Django
agent/                # coletor independente
scripts/              # integração de eventos, sem alterar produção
templates/
static/
tests/
Dockerfile
compose.yaml
.env.example
requirements.txt
```
Módulos previstos: core, accounts, dashboard, servers, agents, containers, applications, databases, backups, storage, metrics, alerts, notifications, reports, audit, api, settings_manager. Criar apenas os necessários à fase; separar models, services, views, serializers e tarefas. Usar custom user antes da primeira migration se necessário.

## Modelagem inicial proposta
Server -> Agent; Server -> Container, StorageMount, DatabaseInstance; DatabaseInstance -> Database; Application -> Server e associações com Container/Database; MetricSample -> recurso e timestamp; BackupPolicy -> Application/Destination; BackupRun -> Policy e ID de execução; IntegrityCheck e RestoreTest separados; AlertRule -> Incident -> Notification; AuditEvent. Definir restrições, índices temporais, unicidade e permissões antes de migrations. Não usar identificadores externos como autorização.

## API proposta (versionar /api/v1/)
- POST /agents/heartbeat/
- POST /metrics/batch/
- POST /inventory/
- POST /backups/events/

Tokens individuais revogáveis, armazenados com proteção adequada; autenticação vincula agente ao servidor autorizado. Validar schemas, limites de lote, timestamps UTC, IDs e tamanho de payload. Eventos idempotentes com identificador único por origem; tolerar reenvios e eventos fora de ordem sem regredir estados. Usar HTTPS, timeout, backoff com jitter e fila local limitada. Nunca enviar comandos arbitrários ao coletor.

## Coleta e retenção (valores iniciais ajustáveis)
Heartbeat 60s; hardware/Docker 60s; HTTP 60–120s; PostgreSQL 5min; armazenamento 5min; backups por evento. Definir estado desatualizado após três intervalos esperados, com tolerância configurável. Manter métricas brutas por 7 dias, agregados horários por 90 dias e diários por 365 dias como proposta inicial. Medir volume real; expurgos em lotes, sem apagar histórico de auditoria/backup por engano. Usar timestamps UTC e exibição America/Sao_Paulo configurável.

## Segurança e isolamento
- Web sem Docker socket, sem modo privileged, sem acesso amplo a arquivos do host. Coletor separado e acesso mínimo; Docker API/socket equivale a privilégio elevado mesmo com montagem :ro. Restringir operações no coletor ou proxy dedicado e testar endpoints permitidos.
- Métricas do host devem ser efetivamente do host, não apenas do container; documentar namespaces/montagens necessários e limitações de ZimaOS. SMART pode exigir helper restrito; não ampliar privilégios da web.
- PostgreSQL: usuário monitor dedicado, grants mínimos; avaliar pg_monitor e exposição de metadados. Não ler dados de negócio nem armazenar credenciais administrativas. Banco próprio do monitor com usuário exclusivo, mesmo em instância compartilhada.
- HTTP checks: allowlist de destinos autorizados, bloquear destinos não aprovados, metadata cloud, redirecionamentos e DNS rebinding; permitir IPs privados somente quando explicitamente cadastrados e validados. Timeouts e limites de resposta.
- CSRF, cookies seguros, controle de acesso por objeto, rate limiting, logs sanitizados, TLS validado, segredos fora do Git. API não deve confiar em IDs enviados pelo cliente sem verificar vínculo.
- Não expor bancos, agentes administrativos ou Docker API à internet. Acesso ao painel via rede privada ou proxy autenticado conforme autorização.

## Deploy e operação
Compose separado do restante da infraestrutura, rede própria, volumes persistentes, healthchecks, usuário não root onde possível, limites de recursos após medição. PostgreSQL exclusivo ou externo configurável por env. Não executar migrations em produção automaticamente sem procedimento aprovado. Documentar rollback e backup do monitor; monitorar heartbeat externamente. Evitar dependências pesadas até necessidade comprovada. Validar compatibilidade ZimaOS, persistência de serviços após reboot e caminhos reais antes de instalar.

## Decisões pendentes
Hardware e consumo atual; versão ZimaOS/Docker/Compose; SO remoto; rede/VPN; nomes e volumes; mecanismo de autenticação do proxy; versões PostgreSQL; destino e formato dos eventos de backup existentes. Nenhuma dessas informações foi verificada no servidor.
