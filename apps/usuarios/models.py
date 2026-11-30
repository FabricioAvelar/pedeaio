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

# class Favorito(models.Model):
#     usuario = models.ForeignKey(Usuario, on_delete=models.CASCADE)
#     produto = models.CharField(max_length=100)
#     def __str__(self):
#         return self.produto

# class Cupom(models.Model):
#     codigo = models.CharField(max_length=30)
#     desconto = models.IntegerField()
#     ativo = models.BooleanField(default=True)
#     def __str__(self):
#         return self.codigo
