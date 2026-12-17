# Execução e atualização

## Serviço de alertas

Com a coleta habilitada, a atualização cria o serviço `alertas` após a verificação da web. As migrações são aditivas e preservam os chamados. Gravar a URL do webhook por entrada privada no arquivo `/var/lib/infra-credencial/discord` do serviço de alertas, como usuário da aplicação com modo 0600. O processo relê o arquivo a cada ciclo. Para o teste de entrega autorizado, executar `python manage.py monitorar_alertas --teste-discord` nesse serviço. O teste não cria incidente. A fila aguarda enquanto não houver credencial válida.

Para suspender envios, parar apenas o serviço `alertas`. A coleta continua independente. Antes de voltar para uma versão sem alertas, preservar o banco e verificar as notificações que não têm chamado. O código antigo não reconhece essa origem. Evitar desfazer migrações com eventos já persistidos.

## Verificação externa opcional

Executar em outra máquina sempre ligada, com Python 3.10 ou superior e acesso ao ZimaOS pela rede privada. A partir da pasta que contém `agent`, use `python -m agent.vigia IP_TAILSCALE ARQUIVO_PRIVADO ARQUIVO_DE_ESTADO`. O segundo argumento é o caminho para a credencial de envio. Escolher caminhos privados e diferentes fora do repositório. Manter uma única instância supervisionada.

O processo consulta a página de login na porta 8030 a cada minuto, sem autenticação nem redirecionamento. Após três falhas consecutivas envia um aviso. O primeiro sucesso após a falha envia a recuperação. A verificação detecta perda de acesso pelo caminho monitorado, inclusive falha da rede ou da aplicação. Ela depende de energia e internet no equipamento externo. O destino externo ainda precisa ser definido.

## Desenvolvimento local

Use o ambiente virtual e as dependências da [plataforma de chamados](../README.md). Para um projeto novo, siga primeiro as instruções de criação do banco e do superadministrador. Para atualizar uma instalação de desenvolvimento existente, confira o banco de destino, faça uma [cópia consistente](BACKUP_PROJECT.md) e execute na raiz com o ambiente virtual ativo.

```text
python manage.py check
python manage.py migrate infra --plan
python manage.py migrate infra
python manage.py runserver 127.0.0.1:8000
```

Acesse [InfraMonitor local](http://127.0.0.1:8000/inframonitor/) com a conta habitual. Se o login abrir o dashboard, escolha InfraMonitor no menu. Para validar em ambiente de testes isolado, execute `python -m pytest infra` e `python -m pytest`. Use configuração de desenvolvimento, com SQLite e sem Redis de produção.

## Instalação com coleta local no ZimaOS

1. Trabalhe na máquina de desenvolvimento, valide os testes e envie os commits revisados para `master`. Na primeira instalação, clone o projeto em uma pasta privada na partição de dados e crie `.env.production` a partir de `.env.vps.example`, com chaves aleatórias próprias, permissão 0600 e nenhuma credencial do SSH.
2. Confirme a porta livre, o modo do Tailscale e o endereço de destino. Em modo de usuário, teste se o encaminhamento alcança o loopback antes de usar `WEB_BIND_IP=127.0.0.1`. Preencha `WEB_ACCESS_HOST`, `ALLOWED_HOSTS` e `CSRF_TRUSTED_ORIGINS` com o endereço privado correto. Inclua localhost e 127.0.0.1 em ALLOWED_HOSTS. A opção HTTP só atende à rede privada nesse cenário.
3. Para um único servidor Linux, defina `INFRA_COLETOR=1`, o GID real do socket em `DOCKER_GID` e a interface em `INFRA_INTERFACE`. Verifique as montagens de sensores e a partição de dados. O módulo de coleta deve ter uma fila e uma credencial exclusivas por máquina.
4. Na primeira instalação, execute `./atualizar.sh --sim --forcar`. Use `./atualizar.sh` nas seguintes. O script executa backup quando o banco está ativo e aplica apenas o projeto de Chamados.
5. Cadastre o servidor, vincule os sistemas, conceda acesso de leitura e substitua ID pelo código numérico do servidor no comando abaixo. Use a configuração local do cliente Docker que tem acesso ao Compose. Aguarde dois ciclos de 60 segundos para conferir os deltas dos containers.

```sh
docker compose -f compose.vps.yaml -f compose.infra.yaml --env-file .env.production exec -T ingestao python manage.py emitir_token_infra ID /var/lib/infra-credencial/token
```

O arquivo permanece no volume exclusivo de ingestão. Em caso de rotação revogue a credencial, retire o arquivo antigo desse caminho e emita a nova. O importador recarrega o arquivo a cada ciclo. Confira a consulta por usuário, os horários de coleta, o inventário e a continuidade das aplicações já instaladas.

## Antes da publicação no ZimaOS

O módulo usa o Dockerfile, os arquivos Compose e os exemplos de ambiente da aplicação. A configuração de exemplo da VPS serve HTTP e a API de agentes exige HTTPS fora do teste local. Validar TLS, cabeçalhos do proxy, isolamento e persistência antes de enviar credenciais. O Dockerfile da plataforma executa migrações na inicialização. Revisar o plano e aprovar a janela de atualização antes de recriar o serviço.

Testar a imagem e as migrações com PostgreSQL isolado, além do login, permissões por servidor, recepção de sinais, revogação e regressão dos chamados. Validar o ambiente real e o plano de retorno com o responsável antes de publicar.

## Reversão

A migração inicial acrescenta tabelas próprias. Em caso de necessidade, voltar à versão anterior da aplicação e preservar as novas tabelas e os dados. Validar login, chamados e chat. Reverter a migração apagaria os cadastros do monitor. Qualquer restauração integral do banco compartilhado exige avaliar os registros de chamados feitos desde a cópia e obter autorização.
