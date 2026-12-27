from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from apps.core.forms import CadastroForm
from apps.usuarios import validators
from apps.usuarios.forms import EnderecoForm
from apps.usuarios.models import Usuario, Endereco


class ValidatorsTests(TestCase):
    def test_normalizar_cpf_aceita_com_e_sem_pontuacao(self):
        self.assertEqual(validators.normalizar_cpf('123.456.789-01'), '12345678901')
        self.assertEqual(validators.normalizar_cpf('12345678901'), '12345678901')
        self.assertEqual(validators.normalizar_cpf(' 123 456 789 01 '), '12345678901')

    def test_normalizar_cpf_recusa_tamanho_errado(self):
        for ruim in ('123.456.789-0', '', 'abc', '123456789012'):
            with self.assertRaises(ValidationError, msg=ruim):
                validators.normalizar_cpf(ruim)

    def test_por_padrao_nao_valida_os_digitos_verificadores(self):
        # CPF de teste (dígitos inválidos) continua aceito enquanto a validação está desligada
        self.assertEqual(validators.normalizar_cpf('123.456.789-10'), '12345678910')

    def test_validacao_dos_digitos_pode_ser_ligada(self):
        self.assertTrue(validators.cpf_valido('52998224725'))
        self.assertFalse(validators.cpf_valido('12345678910'))
        self.assertFalse(validators.cpf_valido('11111111111'))

        with patch.object(validators, 'VALIDAR_DIGITOS_CPF', True):
            with self.assertRaises(ValidationError):
                validators.normalizar_cpf('123.456.789-10')
            self.assertEqual(validators.normalizar_cpf('529.982.247-25'), '52998224725')

    def test_formatar_cpf(self):
        self.assertEqual(validators.formatar_cpf('12345678901'), '123.456.789-01')
        self.assertEqual(validators.formatar_cpf('123'), '123')

    def test_normalizar_e_formatar_cep(self):
        self.assertEqual(validators.normalizar_cep('59000-000'), '59000000')
        self.assertEqual(validators.normalizar_cep(''), '')
        self.assertEqual(validators.normalizar_cep(None), '')
        with self.assertRaises(ValidationError):
            validators.normalizar_cep('5900')
        self.assertEqual(validators.formatar_cep('59000000'), '59000-000')


class CadastroComCpfTests(TestCase):
    def dados(self, **mudancas):
        dados = {
            'first_name': 'Maria', 'last_name': 'Silva', 'email': 'maria@exemplo.com',
            'cpf': '123.456.789-01', 'nascimento': '2000-05-20',
            'password1': 'Senha@12345', 'password2': 'Senha@12345',
        }
        dados.update(mudancas)
        return dados

    def test_formulario_aceita_cpf_com_pontuacao_e_limpa_para_numeros(self):
        form = CadastroForm(data=self.dados())
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['cpf'], '12345678901')

    def test_pagina_de_cadastro_salva_so_os_numeros(self):
        r = self.client.post(reverse('register'), self.dados())
        self.assertEqual(r.status_code, 302)
        usuario = Usuario.objects.get(pk='12345678901')
        self.assertEqual(usuario.username, 'maria@exemplo.com')
        self.assertEqual(usuario.cpf_formatado, '123.456.789-01')

    def test_cpf_duplicado_e_recusado_mesmo_com_pontuacao_diferente(self):
        self.client.post(reverse('register'), self.dados())

        r = self.client.post(reverse('register'), self.dados(cpf='12345678901', email='outra@exemplo.com'))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Usuario.objects.count(), 1)

    def test_cpf_com_tamanho_errado_e_recusado(self):
        form = CadastroForm(data=self.dados(cpf='123.456.789-0'))
        self.assertFalse(form.is_valid())
        self.assertIn('cpf', form.errors)


class EnderecoComCepTests(TestCase):
    def setUp(self):
        self.usuario = Usuario.objects.create_user(
            username='maria@exemplo.com', email='maria@exemplo.com', password='Senha@12345',
            cpf='12345678901', nascimento='2000-05-20',
        )

    def dados(self, **mudancas):
        dados = {'cep': '59000-000', 'rua': 'Rua A', 'numero': '10', 'cidade': 'Natal', 'estado': 'RN'}
        dados.update(mudancas)
        return dados

    def test_formulario_limpa_o_cep_para_numeros(self):
        form = EnderecoForm(data=self.dados())
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['cep'], '59000000')

    def test_cep_e_opcional(self):
        form = EnderecoForm(data=self.dados(cep=''))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['cep'], '')

    def test_cep_com_tamanho_errado_e_recusado(self):
        form = EnderecoForm(data=self.dados(cep='5900'))
        self.assertFalse(form.is_valid())
        self.assertIn('cep', form.errors)

    def test_pagina_de_cadastro_de_endereco_salva_o_cep(self):
        self.client.force_login(self.usuario)
        r = self.client.post(reverse('endereco_cadastrar'), self.dados())
        self.assertEqual(r.status_code, 302)

        endereco = Endereco.objects.get(usuario=self.usuario)
        self.assertEqual(endereco.cep, '59000000')
        self.assertEqual(endereco.cep_formatado, '59000-000')

    def test_campo_do_cep_tem_os_atributos_que_o_javascript_usa(self):
        html = str(EnderecoForm()['cep'])
        self.assertIn('data-mask="cep"', html)
        self.assertIn('data-cep', html)
