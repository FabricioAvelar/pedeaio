import re

from django.core.exceptions import ValidationError

# Quando ligar a validação dos dígitos verificadores do CPF, troque para True.
# Atenção: CPFs de teste (como 123.456.789-10) passam a ser recusados.
VALIDAR_DIGITOS_CPF = False


def so_numeros(valor):
    return re.sub(r'\D', '', valor or '')


def cpf_valido(cpf):
    """Confere os dígitos verificadores de um CPF com 11 números."""
    if len(cpf) != 11 or cpf == cpf[0] * 11:
        return False

    for tamanho in (9, 10):
        soma = sum(int(cpf[i]) * (tamanho + 1 - i) for i in range(tamanho))
        digito = (soma * 10) % 11 % 10
        if digito != int(cpf[tamanho]):
            return False

    return True


def normalizar_cpf(valor):
    """Aceita o CPF com ou sem pontuação e devolve só os 11 números."""
    cpf = so_numeros(valor)

    if len(cpf) != 11:
        raise ValidationError('Informe um CPF com 11 números.')

    if VALIDAR_DIGITOS_CPF and not cpf_valido(cpf):
        raise ValidationError('CPF inválido.')

    return cpf


def formatar_cpf(cpf):
    """12345678901 -> 123.456.789-01 (devolve como veio se não tiver 11 números)."""
    cpf = so_numeros(cpf)
    if len(cpf) != 11:
        return cpf
    return f'{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}'


def normalizar_cep(valor):
    """Aceita o CEP com ou sem hífen e devolve só os 8 números ('' se vier vazio)."""
    cep = so_numeros(valor)

    if cep and len(cep) != 8:
        raise ValidationError('Informe um CEP com 8 números.')

    return cep


def formatar_cep(cep):
    """59000000 -> 59000-000 (devolve como veio se não tiver 8 números)."""
    cep = so_numeros(cep)
    if len(cep) != 8:
        return cep
    return f'{cep[:5]}-{cep[5:]}'
