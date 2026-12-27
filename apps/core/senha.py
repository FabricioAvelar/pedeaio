import hashlib

from django.contrib.auth import views as auth_views
from django.contrib.auth.forms import PasswordResetForm, SetPasswordForm
from django.core.cache import cache
from django.shortcuts import redirect
from django.urls import reverse_lazy

from . import tentativas

MAX_PEDIDOS_POR_HORA = 3


class NovaSenhaForm(SetPasswordForm):
    """Define a nova senha e encerra os acessos antigos da API (JWT) da conta."""

    def save(self, commit=True):
        usuario = super().save(commit=commit)

        if commit:
            tentativas.limpar(usuario.email)

            from rest_framework_simplejwt.token_blacklist.models import (
                BlacklistedToken,
                OutstandingToken,
            )

            for token in OutstandingToken.objects.filter(user=usuario):
                BlacklistedToken.objects.get_or_create(token=token)

        return usuario


def pedido_permitido(email):
    """Conta o pedido de link desse e-mail; False depois de MAX_PEDIDOS_POR_HORA na última hora."""
    email = email.strip().lower()
    chave = 'senha-reset:' + hashlib.sha256(email.encode()).hexdigest()

    cache.add(chave, 0, timeout=3600)
    try:
        pedidos = cache.incr(chave)
    except ValueError:
        pedidos = 1

    return pedidos <= MAX_PEDIDOS_POR_HORA


class SolicitarRedefinicaoView(auth_views.PasswordResetView):
    template_name = 'senha/esqueci.html'
    email_template_name = 'senha/email.txt'
    html_email_template_name = 'senha/email.html'
    subject_template_name = 'senha/assunto.txt'
    success_url = reverse_lazy('senha_esqueci_enviado')

    def form_valid(self, form):
        if not pedido_permitido(form.cleaned_data['email']):
            return redirect(self.success_url)

        return super().form_valid(form)


class ConfirmarRedefinicaoView(auth_views.PasswordResetConfirmView):
    template_name = 'senha/redefinir.html'
    form_class = NovaSenhaForm
    success_url = reverse_lazy('senha_redefinida')


def enviar_link_redefinicao(request, email):
    """Envia o e-mail de redefinição (mesmo texto do site). Usado pela API; não revela se a conta existe."""
    form = PasswordResetForm({'email': email})

    if form.is_valid() and pedido_permitido(email):
        form.save(
            request=request,
            use_https=request.is_secure(),
            email_template_name=SolicitarRedefinicaoView.email_template_name,
            html_email_template_name=SolicitarRedefinicaoView.html_email_template_name,
            subject_template_name=SolicitarRedefinicaoView.subject_template_name,
        )
