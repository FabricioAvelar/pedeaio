from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login as auth_login, logout
from django.contrib import messages
from django.utils.http import url_has_allowed_host_and_scheme

# Usuário
from .forms import CadastroForm
from apps.usuarios.models import Usuario
from . import tentativas

def register(request):
    if request.method == 'POST':
        form = CadastroForm(request.POST)

        if form.is_valid():
            usuario = form.save(commit=False)
            usuario.username = usuario.email
            usuario.save()

            messages.success(
                request,
                'Conta criada com sucesso! Faça seu login.'
            )

            return redirect('login')

    else:
        form = CadastroForm()

    context = {
        'form': form
    }

    return render(
        request, 'privado/register.html',
        context
    )


def _username_da_conta(email):
    """Aceita o e-mail em qualquer combinação de maiúsculas/minúsculas (contas antigas inclusive)."""
    if Usuario.objects.filter(username=email).exists():
        return email

    contas = list(Usuario.objects.filter(email__iexact=email)[:2])
    if len(contas) == 1:
        return contas[0].username

    return email


def login(request):
    if request.method == 'POST':
        email = (request.POST.get('email') or '').strip()
        password = request.POST.get('password')

        if tentativas.bloqueado(email):
            messages.error(
                request,
                'Muitas tentativas de login. Aguarde 15 minutos ou use '
                '"Esqueci minha senha".'
            )
            return render(request, 'privado/login.html', status=429)

        usuario = authenticate(
            request,
            username=_username_da_conta(email),
            password=password
        )

        if usuario:
            tentativas.limpar(email)
            auth_login(request, usuario)

            proxima_pagina = request.POST.get('next')

            if proxima_pagina and url_has_allowed_host_and_scheme(
                proxima_pagina,
                allowed_hosts={request.get_host()}
            ):
                return redirect(proxima_pagina)

            return redirect('index')

        tentativas.registrar_falha(email)

        conta = Usuario.objects.filter(email__iexact=email, is_active=False).first()

        if conta and conta.check_password(password):
            messages.error(
                request,
                'Esta conta foi desativada. Entre em contato com a loja.'
            )
        else:
            messages.error(
                request, 'Usuário ou senha incorretos.'
            )

    return render(request, 'privado/login.html')

def sair(request):
    logout(request)
    return redirect('index')

def index(request):
    return render(request, 'index.html')
