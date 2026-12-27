import hashlib

from django.contrib.auth import views as auth_views
from django.contrib.auth.forms import SetPasswordForm
from django.core.cache import cache
from django.shortcuts import redirect
from django.urls import reverse_lazy

MAX_PEDIDOS_POR_HORA = 3

class NovaSenhaForm(SetPasswordForm):
    """Define a nova senha e encerra os acessos antigos da API (JWT) da conta"""

    def save(self, commit=True):
        usuario = super().save(commit=commit)

        if commit:
            from rest_framework_simplejwt.token_blacklist.models import (
                BlacklistedToken,
                OutstandingToken,
            )

            for token in OutstandingToken.objects.filter(user=usuario):
                BlacklistedToken.objects.get_or_create(token=token)

        return usuario


class SolicitarRedefinicaoView(auth_views.PasswordResetView):
    template_name = 'senha/esqueci.html'
    email_template_name = 'senha/email.txt'
    html_email_template_name = 'senha/email.html'
    subject_template_name = 'senha/assunto.txt'
    success_url = reverse_lazy('senha_esqueci_enviado')

    def form_valid(self, form):
        # A resposta é sempre a mesma, exista a conta ou não (não revela quem é cliente).
        email = form.cleaned_data['email'].strip().lower()
        chave = 'senha-reset:' + hashlib.sha256(email.encode()).hexdigest()

        cache.add(chave, 0, timeout=3600)
        try:
            pedidos = cache.incr(chave)
        except ValueError:
            pedidos = 1

        if pedidos > MAX_PEDIDOS_POR_HORA:
            return redirect(self.success_url)

        return super().form_valid(form)


class ConfirmarRedefinicaoView(auth_views.PasswordResetConfirmView):
    template_name = 'senha/redefinir.html'
    form_class = NovaSenhaForm
    success_url = reverse_lazy('senha_redefinida')
