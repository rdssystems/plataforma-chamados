# Histórico de mudanças

## 16/12/2026 — Coleta do host

- Inclusão de coleta por minuto, fila local, ingestão com credencial individual e migração `infra.0002_amostra`.
- Detalhe com uso de recursos, série histórica, sensores e inventário de containers. A tela diferencia dados ausentes e desatualizados.
- Implantação opcional por Compose com endereço de publicação configurável. Testes específicos do módulo passaram com SQLite, incluindo 11 cenários de telemetria.

## 16/12/2026 — Integração local

- Novo app Django `infra` com migração aditiva, painel, cadastro e edição de servidores, compartilhamento de leitura por servidor, vínculo com plataformas e atalhos para chamados filtrados.
- Registro de alterações cadastrais, emissão local de token em arquivo privado, revogação por POST e recepção de sinais autenticados com deduplicação e controle de horário.
- Integração no menu, ajustes responsivos e atualização parcial a cada minuto. Arquivos de interface em `templates/infra/`, `static/css/infra.css`, `static/js/infra.js` e `static/img/infra-rede.svg`.
- Validação local com SQLite e `python -m pytest` teve 127 testes aprovados, dos quais 17 do InfraMonitor. `manage.py check` e `makemigrations --check --dry-run` sem pendências. Os dois arquivos Compose passaram por `config --no-env-resolution --quiet` com exemplos de ambiente.
- Verificados no navegador o menu, cadastro fictício, seleção de leitor e plataforma, filtro, atualização parcial, chamada da lista de chamados e layout responsivo. A migração local foi aplicada após cópia de segurança. Verificação de integridade passou e os dados das 18 tabelas comparadas foram preservados.
- Nenhuma implantação remota ou coleta real. Próximas ações incluem inventário do ZimaOS, validação de HTTPS, Docker e PostgreSQL em ambiente isolado e planejamento do coletor. [Procedimento de reversão](DEPLOYMENT.md).
