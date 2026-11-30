// Preenchimento automático do endereço a partir do CEP (serviço público ViaCEP).
// Requer o campo do CEP com o atributo data-cep e os campos padrão do Django:
// id_rua, id_numero, id_cidade e id_estado.

(function () {
    const campoCep = document.querySelector('[data-cep]');
    if (!campoCep) return;

    const campos = {
        rua: document.getElementById('id_rua'),
        numero: document.getElementById('id_numero'),
        cidade: document.getElementById('id_cidade'),
        estado: document.getElementById('id_estado'),
    };

    const status = document.createElement('small');
    status.className = 'cep-status';
    status.setAttribute('aria-live', 'polite');
    campoCep.insertAdjacentElement('afterend', status);

    let ultimoCep = campoCep.value.replace(/\D/g, '');
    let controleAtual = null;

    function mostrar(texto, tipo) {
        status.textContent = texto;
        status.dataset.tipo = tipo || '';
    }

    // Só preenche o que o ViaCEP devolveu: CEP único de cidade pequena vem sem rua,
    // e isso não pode apagar o que a pessoa já digitou
    function preencher(dados) {
        if (dados.logradouro && campos.rua) campos.rua.value = dados.logradouro;
        if (dados.localidade && campos.cidade) campos.cidade.value = dados.localidade;
        if (dados.uf && campos.estado) campos.estado.value = dados.uf;
    }

    async function buscar(cep) {
        if (controleAtual) controleAtual.abort();

        const meuControle = new AbortController();
        controleAtual = meuControle;
        const limite = setTimeout(function () { meuControle.abort(); }, 6000);

        mostrar('Buscando CEP...');

        try {
            const resposta = await fetch('https://viacep.com.br/ws/' + cep + '/json/', {
                signal: meuControle.signal,
            });
            if (!resposta.ok) throw new Error('HTTP ' + resposta.status);

            const dados = await resposta.json();

            if (dados.erro) {
                mostrar('CEP não encontrado. Preencha o endereço manualmente.', 'aviso');
                return;
            }

            preencher(dados);

            if (dados.logradouro) {
                mostrar('Endereço preenchido. Informe o número.', 'ok');
                if (campos.numero) campos.numero.focus();
            } else {
                mostrar('Cidade preenchida. Informe a rua e o número.', 'ok');
                if (campos.rua) campos.rua.focus();
            }
        } catch (erro) {
            if (erro.name === 'AbortError' && controleAtual !== meuControle) return;
            mostrar('Não foi possível consultar o CEP agora. Preencha o endereço manualmente.', 'aviso');
        } finally {
            clearTimeout(limite);
        }
    }

    campoCep.addEventListener('input', function () {
        const cep = campoCep.value.replace(/\D/g, '');

        if (cep.length < 8) {
            ultimoCep = '';
            mostrar('');
            return;
        }

        if (cep.length === 8 && cep !== ultimoCep) {
            ultimoCep = cep;
            buscar(cep);
        }
    });
})();
