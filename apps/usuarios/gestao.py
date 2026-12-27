from django.core import signing
from django.db import transaction
from django.db.models import Q

from .models import HistoricoUsuario, PERFIS, SAL_REF_GESTAO, Usuario
from .validators import so_numeros


class ErroGestao(Exception):
    """Alteração recusada. A mensagem pode ser mostrada ao administrador."""


def _nome(usuario):
    return usuario.get_full_name().strip() or usuario.email

def motivo_bloqueio(autor, alvo):
    if autor.pk == alvo.pk:
        return 'Você não pode alterar a sua própria conta por aqui.'
    if alvo.is_superuser and not autor.is_superuser:
        return 'Somente um superusuário pode alterar outro superusuário.'
    return ''

def _registrar(autor, alvo, acao, de, para):
    HistoricoUsuario.objects.create(
        alvo=alvo,
        alvo_nome=_nome(alvo),
        autor=autor,
        autor_nome=_nome(autor),
        acao=acao,
        de=de,
        para=para,
    )

@transaction.atomic
def alterar_perfil(autor, alvo, novo_perfil):
    if novo_perfil not in PERFIS:
        raise ErroGestao('Perfil inválido.')

    motivo = motivo_bloqueio(autor, alvo)
    if motivo:
        raise ErroGestao(motivo)

    if alvo.perfil == novo_perfil:
        raise ErroGestao(f'{_nome(alvo)} já está como {PERFIS[novo_perfil].lower()}.')

    antigo = alvo.perfil_rotulo

    alvo.is_staff = novo_perfil == 'admin'
    alvo.is_entregador = novo_perfil == 'entregador'
    alvo.save(update_fields=['is_staff', 'is_entregador'])

    _registrar(autor, alvo, HistoricoUsuario.ACAO_PERFIL, antigo, alvo.perfil_rotulo)
    return alvo


@transaction.atomic
def alterar_ativo(autor, alvo, ativo):
    motivo = motivo_bloqueio(autor, alvo)
    if motivo:
        raise ErroGestao(motivo)

    if alvo.is_active == ativo:
        raise ErroGestao('A conta já está nesse estado.')

    alvo.is_active = ativo
    alvo.save(update_fields=['is_active'])

    de, para = ('Inativa', 'Ativa') if ativo else ('Ativa', 'Inativa')
    _registrar(autor, alvo, HistoricoUsuario.ACAO_STATUS, de, para)
    return alvo


def usuario_por_ref(ref):
    """Conta a partir do identificador assinado dos links; None se for inválido ou inexistente."""
    try:
        cpf = signing.loads(ref, salt=SAL_REF_GESTAO)
    except signing.BadSignature:
        return None
    return Usuario.objects.filter(pk=cpf).first()


def filtrar_usuarios(parametros):
    usuarios = Usuario.objects.all()

    busca = (parametros.get('q') or '').strip()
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
