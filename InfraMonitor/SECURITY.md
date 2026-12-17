# Segurança da integração

O webhook pertence exclusivamente ao processo de alertas. No ZimaOS, o caminho `/var/lib/infra-credencial/discord` usa um volume diferente do token de ingestão. Usar arquivo privado 0600 e canal restrito aos operadores. O destino é limitado a HTTPS no Discord, sem redirecionamento ou menções automáticas. Não incluir a URL em variáveis do Compose, argumentos, logs ou mensagens. Em caso de exposição, substituir o webhook e revogar o anterior. O acesso ao canal segue as permissões do Discord e deve acompanhar as mudanças de equipe.

O superadministrador gerencia servidores e revoga credenciais. A consulta exige uma conta ativa e vínculo de leitura por servidor, com exceção do superadministrador. As ações web usam sessão e CSRF. A rota de agentes exige credencial própria. O cadastro não inicia conexões com o endereço informado.

A emissão é uma operação de terminal no ambiente Django. Substitua o ID e o caminho do exemplo pelos valores do servidor e de um arquivo novo, em uma pasta privada fora do projeto.

```text
python manage.py emitir_token_infra ID_DO_SERVIDOR "CAMINHO_DO_ARQUIVO"
```

O comando grava um segredo aleatório de 32 bytes codificado em Base64 URL segura. O banco guarda o resumo SHA-256. A criação exclusiva impede sobrescrever um arquivo. Em sistemas POSIX o modo solicitado é 0600. No Windows use uma pasta privada com permissões de acesso adequadas. Entregue o arquivo apenas ao agente correspondente. Nunca inclua o conteúdo no Git, na conversa, em logs ou no corpo de uma URL.

Existe uma credencial ativa por servidor. Para substituí-la, abra **Detalhes → Revogar credencial → Confirmar revogação**, emita outra e atualize o agente. A comunicação volta ao estado desconhecido até o novo sinal. A emissão registra a data e a revogação registra a conta e a data.

HTTPS é obrigatório para o agente fora de desenvolvimento local. Com `DEBUG=True` a API aceita HTTP de loopback para testes. Mantenha o serviço web sem socket Docker, sem acesso aos repositórios de backup e sem comandos remotos. Verifique a proteção do proxy e as permissões do coletor antes de instalar no ZimaOS.
