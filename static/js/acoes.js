// Sem JavaScript os formulários continuam funcionando normalmente (a página recarrega).

(function () {
    'use strict';

    function mostrarMensagem(texto, tipo) {
        let caixa = document.querySelector('.messages-container');

        if (!caixa) {
            caixa = document.createElement('div');
            caixa.className = 'messages-container';
            document.body.appendChild(caixa);
        }

        const mensagem = document.createElement('div');
        mensagem.className = 'message ' + (tipo || 'success');
        mensagem.setAttribute('role', 'status');
        mensagem.textContent = texto;
        caixa.appendChild(mensagem);

        setTimeout(function () {
            mensagem.remove();
            if (!caixa.children.length) caixa.remove();
        }, 3000);
    }

    function tokenCsrf(form) {
        const campo = form.querySelector('input[name="csrfmiddlewaretoken"]');
        return campo ? campo.value : '';
    }

    async function enviar(form) {
        const resposta = await fetch(form.action, {
            method: 'POST',
            body: new FormData(form),
            credentials: 'same-origin',
            headers: {
                'X-Requested-With': 'XMLHttpRequest',
                'X-CSRFToken': tokenCsrf(form),
                'Accept': 'application/json',
            },
        });

        let dados = null;
        try {
            dados = await resposta.json();
        } catch (erro) {
            // resposta sem JSON (ex: erro do servidor)
        }

        return { status: resposta.status, dados: dados };
    }


    // ---------- o que muda na tela depois de cada ação ----------
    function atualizarCoracao(form, favorito) {
        const botao = form.querySelector('.btn-favorito');
        if (!botao) return;

        botao.classList.toggle('ativo', favorito);
        botao.title = favorito ? 'Remover dos favoritos' : 'Adicionar aos favoritos';

        const icone = botao.querySelector('i');
        if (icone) {
            icone.classList.toggle('bi-heart-fill', favorito);
            icone.classList.toggle('bi-heart', !favorito);
        }
    }

    function removerCartao(form) {
        const cartao = form.closest('.favorito-card');
        if (!cartao) return;

        cartao.style.transition = 'opacity .3s ease, transform .3s ease';
        cartao.style.opacity = '0';
        cartao.style.transform = 'scale(.97)';

        setTimeout(function () {
            cartao.remove();
            // Recarrega para o servidor mostrar a tela "sem favoritos"
            if (!document.querySelector('.favorito-card')) window.location.reload();
        }, 300);
    }

    function confirmarNoBotao(botao) {
        if (!botao) return;
        const textoOriginal = botao.textContent;
        botao.textContent = 'Adicionado ✓';
        setTimeout(function () { botao.textContent = textoOriginal; }, 1500);
    }

    document.addEventListener('submit', async function (evento) {
        const form = evento.target;
        if (!form.matches || !form.matches('form[data-ajax]')) return;

        evento.preventDefault();
        if (form.dataset.enviando) return;   // evita clique duplo

        form.dataset.enviando = '1';
        const botao = form.querySelector('button[type="submit"]');
        if (botao) botao.disabled = true;

        try {
            const resultado = await enviar(form);
            const dados = resultado.dados;

            if (resultado.status === 401 && dados && dados.login_url) {
                const volta = window.location.pathname + window.location.search;
                window.location.href = dados.login_url + '?next=' + encodeURIComponent(volta);
                return;
            }

            if (!dados) throw new Error('resposta inesperada');

            mostrarMensagem(dados.mensagem, dados.tipo || (dados.ok ? 'success' : 'error'));

            if (dados.ok) {
                if (form.dataset.ajax === 'favorito') {
                    atualizarCoracao(form, dados.favorito);
                    if (!dados.favorito && 'removerCard' in form.dataset) removerCartao(form);
                } else if (form.dataset.ajax === 'carrinho') {
                    confirmarNoBotao(botao);
                }
            }
        } catch (erro) {
            mostrarMensagem('Não foi possível concluir agora. Tente novamente.', 'error');
        } finally {
            delete form.dataset.enviando;
            if (botao) botao.disabled = false;
        }
    });
})();
