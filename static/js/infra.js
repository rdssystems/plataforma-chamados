// Se a sessão expirar ou a atualização falhar, não mantenha indicadores antigos em tela.
(() => {
    const leituras = document.getElementById('infra-leituras');
    const falha = document.getElementById('infra-falha');
    let tabelaAberta = false;
    let posicao = 0;
    leituras.addEventListener('htmx:beforeSwap', event => {
        tabelaAberta = document.getElementById('historico-tabela')?.open;
        posicao = leituras.querySelector('.infra-historico')?.scrollTop || 0;
        if (event.detail.xhr.getResponseHeader('X-Infra-Painel') !== '1') {
            event.detail.shouldSwap = false;
        }
    });
    leituras.addEventListener('htmx:afterSwap', () => {
        const tabela = document.getElementById('historico-tabela');
        if (tabela && tabelaAberta) {
            tabela.open = true;
            tabela.querySelector('.infra-historico').scrollTop = posicao;
        }
    });
    leituras.addEventListener('htmx:afterRequest', event => {
        const atual = event.detail.successful && event.detail.xhr.getResponseHeader('X-Infra-Painel') === '1';
        falha.hidden = atual;
        leituras.hidden = !atual;
    });
})();
