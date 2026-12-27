"""Limite de tentativas de login: depois de MAX_FALHAS erros seguidos, o e-mail fica bloqueado por um tempo."""
import hashlib

from django.core.cache import cache

MAX_FALHAS = 5
JANELA = 15 * 60   # segundos; a contagem começa na primeira falha


def _chave(email):
    # Conta qualquer e-mail digitado, exista a conta ou não (não revela quem é cliente)
    return 'login-falhas:' + hashlib.sha256(email.strip().lower().encode()).hexdigest()


def bloqueado(email):
    return cache.get(_chave(email), 0) >= MAX_FALHAS


def registrar_falha(email):
    chave = _chave(email)
    cache.add(chave, 0, timeout=JANELA)
    try:
        cache.incr(chave)
    except ValueError:
        cache.set(chave, 1, timeout=JANELA)


def limpar(email):
    cache.delete(_chave(email))
