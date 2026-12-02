from functools import wraps

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import resolve_url


def eh_ajax(request):
    """True quando a chamada vem do JavaScript do site (fetch com este cabeçalho)."""
    return request.headers.get('x-requested-with') == 'XMLHttpRequest'


def login_required_ajax(view):
    """Igual ao login_required, mas responde 401 em JSON para as chamadas do JavaScript."""
    protegida = login_required(view)

    @wraps(view)
    def interna(request, *args, **kwargs):
        if eh_ajax(request) and not request.user.is_authenticated:
            return JsonResponse(
                {
                    'ok': False,
                    'mensagem': 'Entre na sua conta para continuar.',
                    'tipo': 'error',
                    'login_url': resolve_url(settings.LOGIN_URL),
                },
                status=401,
            )
        return protegida(request, *args, **kwargs)

    return interna