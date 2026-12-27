from django.db import transaction
from .models import HistoricoUsuario, PERFIS

class ErroGestao(Exception):
    """Alteração recusada. A mensagem pode ser mostrada ao administrador"""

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