from datetime import date

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

Usuario = get_user_model()


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class EsqueciMinhaSenhaTests(TestCase):
    def setUp(self):
        cache.clear()
        self.usuario = Usuario.objects.create_user(
            username='maria@example.com', email='maria@example.com',
            password='senha-antiga-123', cpf='22222222222',
            nascimento=date(1990, 1, 1), first_name='Maria',
        )

    def pedir(self, email='maria@example.com'):
        return self.client.post(reverse('senha_esqueci'), {'email': email})

    def link_do_email(self):
        corpo = mail.outbox[-1].body
        linha = next(l for l in corpo.splitlines() if '/senha/redefinir/' in l)
        return linha[linha.index('/senha/'):]

    def test_login_tem_link_para_recuperar(self):
        r = self.client.get(reverse('login'))
        self.assertContains(r, f'href="{reverse("senha_esqueci")}"')

    def test_paginas_abrem(self):
        for nome in ('senha_esqueci', 'senha_esqueci_enviado', 'senha_redefinida'):
            self.assertEqual(self.client.get(reverse(nome)).status_code, 200)

    def test_envia_email_com_link_para_conta_existente(self):
        r = self.pedir()
        self.assertRedirects(r, reverse('senha_esqueci_enviado'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['maria@example.com'])
        self.assertIn('/senha/redefinir/', mail.outbox[0].body)
        self.assertTrue(mail.outbox[0].alternatives)   # versão em HTML

    def test_email_aceita_maiusculas(self):
        self.pedir('MARIA@Example.com')
        self.assertEqual(len(mail.outbox), 1)

    def test_conta_inexistente_recebe_a_mesma_resposta_e_nenhum_email(self):
        r = self.pedir('ninguem@example.com')
        self.assertRedirects(r, reverse('senha_esqueci_enviado'))
        self.assertEqual(len(mail.outbox), 0)

    def test_conta_desativada_nao_recebe_email(self):
        self.usuario.is_active = False
        self.usuario.save()
        self.pedir()
        self.assertEqual(len(mail.outbox), 0)

    def test_limite_de_pedidos_por_hora(self):
        for _ in range(5):
            r = self.pedir()
            self.assertRedirects(r, reverse('senha_esqueci_enviado'))
        self.assertEqual(len(mail.outbox), 3)

    def test_fluxo_completo_troca_a_senha(self):
        self.pedir()
        r = self.client.get(self.link_do_email(), follow=True)
        self.assertContains(r, 'Criar nova senha')

        url_form = r.redirect_chain[-1][0]
        r = self.client.post(url_form, {'new_password1': 'Nova-senha-987', 'new_password2': 'Nova-senha-987'})
        self.assertRedirects(r, reverse('senha_redefinida'))

        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password('Nova-senha-987'))

        r = self.client.post(reverse('login'), {'email': 'maria@example.com', 'password': 'Nova-senha-987'})
        self.assertRedirects(r, reverse('index'))

    def test_senhas_diferentes_nao_trocam(self):
        self.pedir()
        r = self.client.get(self.link_do_email(), follow=True)
        r = self.client.post(r.redirect_chain[-1][0], {'new_password1': 'Nova-senha-987', 'new_password2': 'outra'})
        self.assertEqual(r.status_code, 200)
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password('senha-antiga-123'))

    def test_link_so_funciona_uma_vez(self):
        self.pedir()
        link = self.link_do_email()
        r = self.client.get(link, follow=True)
        self.client.post(r.redirect_chain[-1][0], {'new_password1': 'Nova-senha-987', 'new_password2': 'Nova-senha-987'})

        r = self.client_class().get(link, follow=True)
        self.assertContains(r, 'Link inválido')

    def test_link_adulterado_e_invalido(self):
        r = self.client.get(reverse('senha_redefinir', args=['MjIyMjIyMjIyMjI', 'abc-123']), follow=True)
        self.assertContains(r, 'Link inválido')

    def test_trocar_a_senha_revoga_tokens_da_api(self):
        refresh = RefreshToken.for_user(self.usuario)
        self.assertEqual(OutstandingToken.objects.filter(user=self.usuario).count(), 1)

        self.pedir()
        r = self.client.get(self.link_do_email(), follow=True)
        self.client.post(r.redirect_chain[-1][0], {'new_password1': 'Nova-senha-987', 'new_password2': 'Nova-senha-987'})

        self.assertEqual(BlacklistedToken.objects.filter(token__user=self.usuario).count(), 1)


class RegrasDeSenhaIguaisAoCadastroTests(TestCase):
    """A redefinição usa as mesmas regras de senha do cadastro."""

    SENHAS_FRACAS = ['abc12', '12345678', 'password', 'maria123']  # curta, só números, comum, parecida com o nome

    def setUp(self):
        cache.clear()
        self.usuario = Usuario.objects.create_user(
            username='maria@example.com', email='maria@example.com',
            password='senha-antiga-123', cpf='22222222222',
            nascimento=date(1990, 1, 1), first_name='Maria',
        )

    def abrir_formulario(self):
        with override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend'):
            self.client.post(reverse('senha_esqueci'), {'email': 'maria@example.com'})
        linha = next(l for l in mail.outbox[-1].body.splitlines() if '/senha/redefinir/' in l)
        r = self.client.get(linha[linha.index('/senha/'):], follow=True)
        return r.redirect_chain[-1][0]

    def test_redefinicao_recusa_senhas_fracas(self):
        url = self.abrir_formulario()
        for senha in self.SENHAS_FRACAS:
            r = self.client.post(url, {'new_password1': senha, 'new_password2': senha})
            self.assertEqual(r.status_code, 200, senha)
            self.assertTrue(r.context['form'].errors, senha)

        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password('senha-antiga-123'))

    def test_cadastro_recusa_as_mesmas_senhas(self):
        from apps.core.forms import CadastroForm
        for senha in self.SENHAS_FRACAS:
            form = CadastroForm({
                'first_name': 'Maria', 'last_name': 'Silva', 'email': 'nova@example.com',
                'cpf': '39053344705', 'nascimento': '1990-01-01',
                'password1': senha, 'password2': senha,
            })
            self.assertFalse(form.is_valid(), senha)
            self.assertIn('password2', form.errors, senha)

    def test_senha_forte_e_aceita(self):
        url = self.abrir_formulario()
        r = self.client.post(url, {'new_password1': 'Cafe-com-Leite-42', 'new_password2': 'Cafe-com-Leite-42'})
        self.assertRedirects(r, reverse('senha_redefinida'))
