// Máscaras de digitação. Uso: <input data-mask="cpf"> ou <input data-mask="cep">
// É só visual: o servidor remove a pontuação de qualquer jeito.

(function () {
    const mascaras = {
        cpf: function (valor) {
            const n = valor.replace(/\D/g, '').slice(0, 11);
            return n
                .replace(/(\d{3})(\d)/, '$1.$2')
                .replace(/(\d{3})(\d)/, '$1.$2')
                .replace(/(\d{3})(\d{1,2})$/, '$1-$2');
        },
        cep: function (valor) {
            const n = valor.replace(/\D/g, '').slice(0, 8);
            return n.replace(/(\d{5})(\d)/, '$1-$2');
        },
    };

    document.querySelectorAll('[data-mask]').forEach(function (campo) {
        const aplicar = mascaras[campo.dataset.mask];
        if (!aplicar) return;

        campo.value = aplicar(campo.value);
        campo.addEventListener('input', function () {
            campo.value = aplicar(campo.value);
        });
    });
})();
