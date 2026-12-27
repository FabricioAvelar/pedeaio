from datetime import date

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.core.tentativas import MAX_FALHAS

Usuario = get_user_model()

DADOS_CADASTRO = {
    'first_name': 'Ana', 'last_name': 'Lima', 'email': 'ana@example.com',
    'cpf': '39053344705', 'nascimento': '1990-01-01',
    'password1': 'Cafe-com-Leite-42', 'password2': 'Cafe-com-Leite-42',
}


def criar(email, cpf, **extra):
    return Usuario.objects.create_user(
        username=email, email=email, password='senha-teste-123',
        cpf=cpf, nascimento=date(1990, 1, 1), first_name='Maria', **extra,
    )


class LimiteDeTentativasDeLoginTests(TestCase):
    def setUp(self):
        cache.clear()
        self.maria = criar('maria@example.com', '22222222222')

    def entrar(self, email='maria@example.com', senha='errada'):
        return self.client.post(reverse('login'), {'email': email, 'password': senha})

    def test_bloqueia_depois_de_varias_falhas_mesmo_com_a_senha_certa(self):
        for _ in range(MAX_FALHAS):
            self.assertEqual(self.entrar().status_code, 200)

        r = self.entrar(senha='senha-teste-123')
        self.assertEqual(r.status_code, 429)
        self.assertContains(r, 'Muitas tentativas', status_code=429)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_acerto_antes_do_limite_zera_a_contagem(self):
        for _ in range(MAX_FALHAS - 1):
            self.entrar()
        self.assertEqual(self.entrar(senha='senha-teste-123').status_code, 302)
        self.client.logout()

        for _ in range(MAX_FALHAS - 1):
            self.assertEqual(self.entrar().status_code, 200)
        self.assertEqual(self.entrar(senha='senha-teste-123').status_code, 302)

    def test_bloqueio_vale_por_e_mail_e_nao_atrapalha_os_outros(self):
        criar('jose@example.com', '33333333333')
        for _ in range(MAX_FALHAS):
            self.entrar()
        self.assertEqual(self.entrar('jose@example.com', 'senha-teste-123').status_code, 302)

    def test_conta_inexistente_tambem_e_contada(self):
        for _ in range(MAX_FALHAS):
            self.entrar('ninguem@example.com')
        self.assertEqual(self.entrar('ninguem@example.com').status_code, 429)

    def test_maiusculas_contam_como_o_mesmo_e_mail(self):
        for _ in range(MAX_FALHAS):
            self.entrar('MARIA@example.com')
        self.assertEqual(self.entrar('maria@example.com', 'senha-teste-123').status_code, 429)

    def test_redefinir_a_senha_libera_o_login(self):
        from apps.core.senha import NovaSenhaForm
        for _ in range(MAX_FALHAS):
            self.entrar()

        form = NovaSenhaForm(self.maria, {'new_password1': 'Nova-senha-987', 'new_password2': 'Nova-senha-987'})
        self.assertTrue(form.is_valid())
        form.save()

        self.assertEqual(self.entrar(senha='Nova-senha-987').status_code, 302)


class EmailSemDiferenciarMaiusculasTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_login_aceita_qualquer_combinacao_de_maiusculas(self):
        criar('maria@example.com', '22222222222')
        r = self.client.post(reverse('login'), {'email': 'Maria@Example.COM', 'password': 'senha-teste-123'})
        self.assertRedirects(r, reverse('index'))

    def test_conta_antiga_com_maiuscula_continua_entrando(self):
        criar('Ana@Example.com', '11111111111')
        for digitado in ('Ana@Example.com', 'ana@example.com', 'ANA@EXAMPLE.COM'):
            self.client.logout()
            r = self.client.post(reverse('login'), {'email': digitado, 'password': 'senha-teste-123'})
            self.assertEqual(r.status_code, 302, digitado)

    def test_cadastro_grava_em_minusculas(self):
        self.client.post(reverse('register'), {**DADOS_CADASTRO, 'email': 'Ana@Example.COM'})
        usuario = Usuario.objects.get()
        self.assertEqual(usuario.email, 'ana@example.com')
        self.assertEqual(usuario.username, 'ana@example.com')

    def test_cadastro_recusa_e_mail_repetido_com_outra_caixa(self):
        criar('ana@example.com', '11111111111')
        r = self.client.post(reverse('register'), {**DADOS_CADASTRO, 'email': 'ANA@example.com'})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Já existe um usuário com este e-mail.')
        self.assertEqual(Usuario.objects.count(), 1)

    def test_api_cadastro_normaliza_e_recusa_repetido(self):
        api = APIClient()
        corpo = {
            'cpf': '39053344705', 'first_name': 'Ana', 'last_name': 'Lima', 'email': 'Ana@Example.com',
            'nascimento': '1990-01-01', 'password': 'Cafe-com-Leite-42', 'password2': 'Cafe-com-Leite-42',
        }
        r = api.post(reverse('api_cadastro'), corpo, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(Usuario.objects.get().email, 'ana@example.com')

        r = api.post(reverse('api_cadastro'), {**corpo, 'cpf': '11144477735', 'email': 'ANA@EXAMPLE.COM'}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertIn('email', r.json())

    def test_editar_perfil_recusa_e_mail_de_outra_conta(self):
        criar('ana@example.com', '11111111111')
        maria = criar('maria@example.com', '22222222222')
        self.client.force_login(maria)

        dados = {'first_name': 'Maria', 'last_name': 'S', 'nascimento': '1990-01-01'}
        r = self.client.post(reverse('editar_perfil'), {**dados, 'email': 'ANA@example.com'})
        self.assertEqual(r.status_code, 200)

        r = self.client.post(reverse('editar_perfil'), {**dados, 'email': 'Nova@Example.com'})
        self.assertEqual(r.status_code, 302)
        maria.refresh_from_db()
        self.assertEqual((maria.email, maria.username), ('nova@example.com', 'nova@example.com'))
