# InfraMonitor na Gestão de Chamados

## O que existe hoje

O app Django `infra` funciona com a conta habitual da Gestão de Chamados. O superadministrador abre **InfraMonitor → Cadastrar servidor**, seleciona as plataformas já cadastradas e marca quem poderá consultar aquele servidor. A edição permite retirar o acesso. Os leitores veem os dados e os vínculos autorizados. **Ver chamados** abre a consulta com o filtro de plataforma e mantém as permissões dos chamados.

Os cartões mostram quantos servidores estão em cada situação. O painel consulta os dados a cada 60 segundos com HTMX. A tela de detalhes indica a hora da consulta e permite atualização manual.

| Situação | Interpretação |
| --- | --- |
| Desconhecido | Sem credencial ativa ou sem sinal da credencial atual |
| Sinal recente | Última comunicação do agente nos últimos três minutos |
| Desatualizado | Mais de três minutos desde a última comunicação do agente |

Os sinais medem a comunicação do agente. Falta de sinal também pode indicar problema de rede ou do próprio agente. Abra **Hardware e containers** para consultar CPU, memória, swap, armazenamento, sensores, bateria, energia, tráfego da interface e inventário Docker. A atualização automática ocorre a cada minuto. O histórico de CPU e memória permite consultar a última hora, seis horas ou 24 horas. O estado de cada container é independente da disponibilidade HTTP da aplicação.

## Alertas de infraestrutura

Abra **InfraMonitor → Central de alertas** para consultar incidentes por servidor ou situação. O sino da plataforma reúne mensagens dos chamados e alertas dos servidores autorizados. A página do servidor mostra a condição de cada recurso. Expanda **Cores e limites de alerta** para consultar os critérios. Cinza significa informação ausente ou antiga. Um processo em execução pode estar sem verificação de saúde.

Os alertas cobrem uso sustentado de CPU e memória, ocupação do disco, temperatura da CPU e do SSD, energia, bateria, perda de coleta e Docker. O Discord recebe abertura, aumento de gravidade e recuperação. A entrega aparece no histórico de cada incidente. Os eventos dos backups continuam independentes.

## Cenário confirmado

O ZimaOS hospeda a Gestão de Chamados com o InfraMonitor. A coleta e a ingestão são processos separados. A verificação externa exige instalação em outra máquina.

Se a máquina parar, o painel poderá ficar inacessível junto com as aplicações. Um verificador fora do ZimaOS deverá alertar sobre a ausência de comunicação. Os agendamentos de backup devem poder funcionar mesmo com o painel indisponível.

## Documentos

- [Instalação, atualização e reversão](DEPLOYMENT.md)
- [Contrato de comunicação](API.md)
- [Controles de acesso](SECURITY.md)
- [Backup e recuperação](BACKUP_PROJECT.md)
- [Arquitetura](ARCHITECTURE.md), [etapas](ROADMAP.md) e [mudanças](CHANGELOG.md)
