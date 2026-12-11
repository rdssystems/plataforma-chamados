/*
 * Kanban: o ícone de olho do card abre uma janela com os detalhes do chamado, sem
 * sair do quadro. O conteúdo vem pronto do servidor, com a mesma permissão da tela
 * do chamado. A janela é do Bootstrap: prende o foco, fecha com Esc e devolve o foco
 * ao ícone que a abriu.
 */
(() => {
    'use strict';

    const modal = document.getElementById('modal-detalhes');
    if (!modal) return;

    const corpo = modal.querySelector('[data-detalhes-corpo]');
    const carregando = corpo.innerHTML;
    let pedido = null;

    function erro(texto) {
        const p = document.createElement('p');
        p.className = 'alert alert-danger mb-0';
        p.setAttribute('role', 'alert');
        p.textContent = texto;
        corpo.replaceChildren(p);
    }

    modal.addEventListener('show.bs.modal', async (evt) => {
        const botao = evt.relatedTarget;
        if (!botao) return;
        modal.querySelector('[data-detalhes-codigo]').textContent = botao.dataset.codigo;
        modal.querySelector('[data-detalhes-titulo]').textContent = botao.dataset.titulo;
        modal.querySelector('[data-detalhes-pagina]').href = botao.dataset.urlPagina;
        corpo.innerHTML = carregando;
        corpo.setAttribute('aria-busy', 'true');

        pedido?.abort();
        const atual = pedido = new AbortController();
        try {
            const resposta = await fetch(botao.dataset.url, { credentials: 'same-origin', signal: atual.signal });
            const html = await resposta.text();
            if (atual.signal.aborted) return;
            if (resposta.redirected) erro('Sua sessão terminou. Recarregue a página para entrar de novo.');
            else if (resposta.status === 403) erro('Você não tem permissão para ver este chamado.');
            else if (resposta.status === 404) erro('Este chamado não existe mais. Recarregue a página para atualizar o quadro.');
            else if (!resposta.ok) erro('Não foi possível carregar os detalhes. Feche a janela e tente de novo.');
            else corpo.innerHTML = html;
        } catch (_) {
            if (atual.signal.aborted) return;
            erro('Não foi possível carregar os detalhes. Verifique a conexão e tente de novo.');
        }
        corpo.removeAttribute('aria-busy');
    });

    modal.addEventListener('hidden.bs.modal', () => pedido?.abort());
})();
