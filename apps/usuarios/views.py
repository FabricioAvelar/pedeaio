from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import ProtectedError, Q
from django.http import JsonResponse
from django.views.decorators.http import require_POST

from apps.core.ajax import eh_ajax

# Pedidos
from apps.pedidos.models import Pedido
from apps.produtos.models import Produto

# Usuários
from django.core import signing
from django.http import Http404

from .models import Usuario, Endereco, HistoricoUsuario, PERFIS, SAL_REF_GESTAO
from .gestao import ErroGestao, alterar_ativo, alterar_perfil, motivo_bloqueio
from .validators import so_numeros
from .forms import EnderecoForm, UsuarioEditarForm


@staff_member_required
def dashboard(request):
    total_produtos = Produto.objects.count()
    total_pedidos = Pedido.objects.count()
    total_clientes = Usuario.objects.filter(
        is_staff=False
    ).count()

    pedidos_pendentes = Pedido.objects.filter(
        status='Pendente'
    ).count()

    ultimos_pedidos = Pedido.objects.select_related(
        'usuario'
    ).order_by('-criado_em')[:5]

    context = {
        'total_produtos': total_produtos,
        'total_pedidos': total_pedidos,
        'total_clientes': total_clientes,
        'pedidos_pendentes': pedidos_pendentes,
        'ultimos_pedidos': ultimos_pedidos,
    }

    return render(request, 'privado/dashboard.html', context)

@login_required
def meus_dados(request):
    if request.user.is_staff:
        return redirect('dashboard')

    pedidos = Pedido.objects.filter(
        usuario=request.user
    ).order_by('-criado_em')[:3]

    context = {
        'pedidos': pedidos
    }

    return render(request, 'privado/meus_dados.html', context)

@login_required
def endereco_cadastrar(request):
    if request.method == 'POST':
        form = EnderecoForm(request.POST)
        origem = request.POST.get('origem')

        if form.is_valid():
            endereco = form.save(commit=False)
            endereco.usuario = request.user
            endereco.save()

            messages.success(
                request,
                'Endereço cadastrado com sucesso!'
            )

            if origem == 'carrinho':
                return redirect('finalizar_pedido')

            return redirect('meus_enderecos')

    else:
        form = EnderecoForm()
        origem = request.GET.get('origem')

    context = {
        'form': form,
        'origem': origem,
    }

    return render(request, 'privado/endereco_cadastrar.html', context)

@login_required
def editar_perfil(request):
    if request.method == 'POST':
        form = UsuarioEditarForm(
            request.POST,
            instance=request.user
        )

        if form.is_valid():
            usuario = form.save(commit=False)
            usuario.username = usuario.email
            usuario.save()

            messages.success(request, 'Dados atualizados com sucesso!')
            return redirect('dados_pessoais')
    else:
        form = UsuarioEditarForm(
            instance=request.user
        )

    context = {
        'form': form
    }

    return render(request, 'privado/editar_perfil.html', context)

@login_required
def dados_pessoais(request):
    enderecos = request.user.enderecos.all()

    context = {
        'enderecos': enderecos,
    }

    return render(request, 'privado/dados_pessoais.html', context)

@login_required
def meus_enderecos(request):
    enderecos = request.user.enderecos.all()

    context = {
        'enderecos': enderecos,
    }

    return render(request, 'privado/meus_enderecos.html', context)

@login_required
def endereco_editar(request, endereco_id):
    endereco = get_object_or_404(
        Endereco,
        id=endereco_id,
        usuario=request.user
    )

    if request.method == 'POST':
        form = EnderecoForm(
            request.POST,
            instance=endereco
        )

        if form.is_valid():
            form.save()

            messages.success(
                request,
                'Endereço atualizado com sucesso!'
            )

            return redirect('meus_enderecos')

    else:
        form = EnderecoForm(instance=endereco)

    context = {
        'form': form,
        'endereco': endereco,
    }

    return render(request, 'privado/endereco_editar.html', context)

@login_required
def endereco_excluir(request, endereco_id):
    endereco = get_object_or_404(
        Endereco,
        id=endereco_id,
        usuario=request.user
    )

    if request.method == 'POST':
        try:
            endereco.delete()

            messages.success(
                request,
                'Endereço excluído com sucesso!'
            )

        except ProtectedError:
            messages.error(
                request,
                'Este endereço não pode ser excluído porque está vinculado a um ou mais pedidos.'
            )

    return redirect('meus_enderecos')



# Painel de clientes (admin)

def _usuario_por_ref(ref):
    try:
        cpf = signing.loads(ref, salt=SAL_REF_GESTAO)
    except signing.BadSignature:
        raise Http404('Conta não encontrada.')
    return get_object_or_404(Usuario, pk=cpf)


def _filtrar_usuarios(parametros):
    usuarios = Usuario.objects.all()

    busca = parametros.get('q', '').strip()
    if busca:
        filtro = (
            Q(first_name__icontains=busca)
            | Q(last_name__icontains=busca)
            | Q(email__icontains=busca)
        )
        digitos = so_numeros(busca)
        if digitos:
            filtro |= Q(cpf__contains=digitos)
        usuarios = usuarios.filter(filtro)

    perfil = parametros.get('perfil', '')
    if perfil == 'admin':
        usuarios = usuarios.filter(is_staff=True)
    elif perfil == 'entregador':
        usuarios = usuarios.filter(is_staff=False, is_entregador=True)
    elif perfil == 'cliente':
        usuarios = usuarios.filter(is_staff=False, is_entregador=False)

    status = parametros.get('status', '')
    if status == 'ativos':
        usuarios = usuarios.filter(is_active=True)
    elif status == 'inativos':
        usuarios = usuarios.filter(is_active=False)

    return usuarios.order_by('first_name', 'email')


def _resposta_gestao(request, ok, mensagem, tipo, status=200, **extra):
    if eh_ajax(request):
        return JsonResponse(
            {'ok': ok, 'mensagem': mensagem, 'tipo': tipo, **extra}, status=status
        )

    getattr(messages, tipo)(request, mensagem)
    destino = request.POST.get('next', '')
    if not destino.startswith('/usuarios/clientes/'):
        destino = '/usuarios/clientes/'
    return redirect(destino)


@staff_member_required
def clientes_gerenciar(request):
    usuarios = _filtrar_usuarios(request.GET)
    pagina = Paginator(usuarios, 15).get_page(request.GET.get('page'))

    for usuario in pagina:
        usuario.motivo_bloqueio = motivo_bloqueio(request.user, usuario)

    parametros = request.GET.copy()
    parametros.pop('page', None)

    context = {
        'pagina': pagina,
        'busca': request.GET.get('q', ''),
        'filtro_perfil': request.GET.get('perfil', ''),
        'filtro_status': request.GET.get('status', ''),
        'perfis': PERFIS,
        'parametros': parametros.urlencode(),
        'total': Usuario.objects.count(),
        'total_ativos': Usuario.objects.filter(is_active=True).count(),
        'total_entregadores': Usuario.objects.filter(is_staff=False, is_entregador=True).count(),
        'total_admins': Usuario.objects.filter(is_staff=True).count(),
    }

    return render(request, 'privado/clientes_gerenciar.html', context)


@staff_member_required
@require_POST
def cliente_alterar_perfil(request, ref):
    alvo = _usuario_por_ref(ref)
    novo = request.POST.get('perfil', '')

    try:
        alterar_perfil(request.user, alvo, novo)
    except ErroGestao as erro:
        return _resposta_gestao(
            request, False, str(erro), 'error', status=400, perfil=alvo.perfil
        )

    return _resposta_gestao(
        request, True,
        f'{alvo.get_full_name() or alvo.email} agora é {alvo.perfil_rotulo.lower()}.',
        'success', perfil=alvo.perfil, perfil_rotulo=alvo.perfil_rotulo,
    )


@staff_member_required
@require_POST
def cliente_alternar_ativo(request, ref):
    alvo = _usuario_por_ref(ref)

    try:
        alterar_ativo(request.user, alvo, not alvo.is_active)
    except ErroGestao as erro:
        return _resposta_gestao(
            request, False, str(erro), 'error', status=400, ativo=alvo.is_active
        )

    nome = alvo.get_full_name() or alvo.email
    if alvo.is_active:
        return _resposta_gestao(request, True, f'Conta de {nome} reativada.', 'success', ativo=True)
    return _resposta_gestao(request, True, f'Conta de {nome} desativada.', 'info', ativo=False)


@staff_member_required
def clientes_historico(request):
    registros = HistoricoUsuario.objects.all()

    cliente = None
    ref = request.GET.get('cliente', '')
    if ref:
        try:
            cliente = Usuario.objects.filter(pk=signing.loads(ref, salt=SAL_REF_GESTAO)).first()
        except signing.BadSignature:
            cliente = None
        registros = registros.filter(alvo=cliente) if cliente else registros.none()

    pagina = Paginator(registros, 20).get_page(request.GET.get('page'))

    context = {
        'pagina': pagina,
        'cliente': cliente,
        'ref': ref,
    }

    return render(request, 'privado/clientes_historico.html', context)
