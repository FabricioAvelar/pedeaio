from django.core import signing
from django.db import models
from django.contrib.auth.models import AbstractUser

from .validators import formatar_cep, formatar_cpf

class Usuario(AbstractUser):
    cpf = models.CharField('CPF', max_length=11, primary_key=True)
    email = models.CharField('E-mail', max_length=200, unique=True)
    nascimento = models.DateField('Data de Nascimento')
    is_entregador = models.BooleanField('Entregador', default=False)   # NOVA LINHA
    
    REQUIRED_FIELDS = ['email', 'cpf', 'nascimento']

    def __str__(self):
        return self.username

    @property
    def cpf_formatado(self):
        return formatar_cpf(self.cpf)

    @property
    def cpf_mascarado(self):
        """CPF com os dígitos do meio escondidos (a tela de gestão não precisa do número inteiro)."""
        digitos = self.cpf or ''
        if len(digitos) != 11:
            return digitos
        return f'***.{digitos[3:6]}.{digitos[6:9]}-**'

    @property
    def ref_gestao(self):
        """Identificador assinado usado nos links do painel (o CPF não aparece em URLs nem em logs)."""
        return signing.dumps(self.cpf, salt=SAL_REF_GESTAO)

    @property
    def perfil(self):
        if self.is_staff:
            return 'admin'
        if self.is_entregador:
            return 'entregador'
        return 'cliente'

    @property
    def perfil_rotulo(self):
        return PERFIS[self.perfil]


SAL_REF_GESTAO = 'usuarios.gestao'

PERFIS = {
    'cliente': 'Cliente',
    'entregador': 'Entregador',
    'admin': 'Administrador',
}


class HistoricoUsuario(models.Model):
    """Registro de quem alterou o perfil ou o status de uma conta pelo painel de clientes."""

    ACAO_PERFIL = 'perfil'
    ACAO_STATUS = 'status'
    ACOES = [
        (ACAO_PERFIL, 'Perfil'),
        (ACAO_STATUS, 'Status da conta'),
    ]

    # Os nomes ficam gravados para o histórico continuar legível se a conta for apagada
    alvo = models.ForeignKey(
        Usuario, null=True, on_delete=models.SET_NULL, related_name='historico'
    )
    alvo_nome = models.CharField(max_length=200)
    autor = models.ForeignKey(
        Usuario, null=True, on_delete=models.SET_NULL, related_name='alteracoes_feitas'
    )
    autor_nome = models.CharField(max_length=200)
    acao = models.CharField(max_length=10, choices=ACOES)
    de = models.CharField(max_length=40)
    para = models.CharField(max_length=40)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-criado_em', '-id']
        verbose_name = 'histórico de usuário'
        verbose_name_plural = 'histórico de usuários'

    def __str__(self):
        return f'{self.autor_nome} alterou {self.alvo_nome}: {self.de} → {self.para}'


class Endereco(models.Model):
    usuario = models.ForeignKey(
        Usuario,
        on_delete=models.CASCADE,
        related_name='enderecos'
    )
    rua = models.CharField(max_length=100)
    numero = models.CharField(max_length=10)
    cidade = models.CharField(max_length=100)
    estado = models.CharField(max_length=2)
    cep = models.CharField('CEP', max_length=8, blank=True)

    def __str__(self):
        return f'{self.rua}, {self.numero} - {self.cidade}/{self.estado}'

    @property
    def cep_formatado(self):
        return formatar_cep(self.cep)
