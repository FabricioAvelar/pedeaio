from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APITestCase
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken
from rest_framework_simplejwt.tokens import RefreshToken

from apps.produtos.models import Categoria, Produto
from apps.usuarios.models import HistoricoUsuario

Usuario = get_user_model()


def criar(email, cpf, nome='', **extra):
    return Usuario.objects.create_user(
        username=email, email=email, password='senha-teste-123',
        cpf=cpf, nascimento=date(1990, 1, 1), first_name=nome, **extra,
    )


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class SenhaApiTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.maria = criar('maria@example.com', '22222222222', 'Maria')

    def pedir(self, email='maria@example.com'):
        return self.client.post(reverse('api_senha_esqueci'), {'email': email}, format='json')

    def uid_e_token(self):
        corpo = mail.outbox[-1].body
        linha = next(l for l in corpo.splitlines() if '/senha/redefinir/' in l)
        uid, token = linha.rstrip('/').rsplit('/senha/redefinir/', 1)[1].split('/')
        return uid, token

    def test_esqueci_envia_email_e_responde_igual_para_conta_inexistente(self):
        r1 = self.pedir()
        r2 = self.pedir('ninguem@example.com')
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.json(), r2.json())
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['maria@example.com'])

    def test_esqueci_valida_email_e_limita_por_endereco(self):
        self.assertEqual(self.pedir('invalido').status_code, 400)
        for _ in range(5):
            self.assertEqual(self.pedir().status_code, 200)
        self.assertEqual(len(mail.outbox), 3)

    def test_redefinir_troca_senha_revoga_tokens_e_link_vale_uma_vez(self):
        refresh = RefreshToken.for_user(self.maria)
        self.pedir()
        uid, token = self.uid_e_token()
        corpo = {'uid': uid, 'token': token, 'password': 'Nova-senha-987', 'password2': 'Nova-senha-987'}

        r = self.client.post(reverse('api_senha_redefinir'), corpo, format='json')
        self.assertEqual(r.status_code, 200)
        self.maria.refresh_from_db()
        self.assertTrue(self.maria.check_password('Nova-senha-987'))
        self.assertEqual(BlacklistedToken.objects.filter(token__user=self.maria).count(), 1)

        r = self.client.post(reverse('api_token'), {'username': 'maria@example.com', 'password': 'Nova-senha-987'}, format='json')
        self.assertEqual(r.status_code, 200)

        r = self.client.post(reverse('api_senha_redefinir'), corpo, format='json')
        self.assertEqual(r.status_code, 400)

    def test_redefinir_recusa_senha_fraca(self):
        self.pedir()
        uid, token = self.uid_e_token()
        for senha in ('abc12', '12345678', 'password'):
            r = self.client.post(reverse('api_senha_redefinir'),
                                 {'uid': uid, 'token': token, 'password': senha, 'password2': senha}, format='json')
            self.assertEqual(r.status_code, 400, senha)
        self.maria.refresh_from_db()
        self.assertTrue(self.maria.check_password('senha-teste-123'))

    def test_redefinir_recusa_senhas_diferentes_e_link_falso(self):
        self.pedir()
        uid, token = self.uid_e_token()
        r = self.client.post(reverse('api_senha_redefinir'),
                             {'uid': uid, 'token': token, 'password': 'Nova-senha-987', 'password2': 'x'}, format='json')
        self.assertEqual(r.status_code, 400)

        r = self.client.post(reverse('api_senha_redefinir'),
                             {'uid': uid, 'token': 'falso', 'password': 'Nova-senha-987', 'password2': 'Nova-senha-987'}, format='json')
        self.assertEqual(r.status_code, 400)
        self.maria.refresh_from_db()
        self.assertTrue(self.maria.check_password('senha-teste-123'))


class ClientesApiTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.admin = criar('admin@example.com', '11111111111', 'Ana', is_staff=True)
        self.maria = criar('maria@example.com', '22222222222', 'Maria')
        self.jose = criar('jose@example.com', '33333333333', 'José', is_entregador=True)
        self.client.force_authenticate(self.admin)

    def test_so_administrador_acessa(self):
        for usuario in (None, self.maria):
            self.client.force_authenticate(usuario)
            for nome in ('api_clientes', 'api_clientes_historico'):
                esperado = 403 if usuario else 401
                self.assertEqual(self.client.get(reverse(nome)).status_code, esperado)
            r = self.client.patch(reverse('api_cliente_ativo', args=[self.jose.ref_gestao]), {'ativo': False}, format='json')
            self.assertIn(r.status_code, (401, 403))
        self.jose.refresh_from_db()
        self.assertTrue(self.jose.is_active)

    def test_lista_com_busca_filtros_e_cpf_mascarado(self):
        r = self.client.get(reverse('api_clientes'))
        self.assertEqual(r.json()['count'], 3)
        item = next(i for i in r.json()['results'] if i['email'] == 'maria@example.com')
        self.assertEqual(item['cpf'], '***.222.222-**')
        self.assertEqual(item['perfil'], 'cliente')
        self.assertTrue(item['ativo'])

        def emails(**params):
            return [i['email'] for i in self.client.get(reverse('api_clientes'), params).json()['results']]

        self.assertEqual(emails(q='mari'), ['maria@example.com'])
        self.assertEqual(emails(q='333.333.333-33'), ['jose@example.com'])
        self.assertEqual(emails(perfil='entregador'), ['jose@example.com'])
        self.assertEqual(emails(perfil='admin'), ['admin@example.com'])

    def test_paginacao(self):
        for i in range(20):
            criar(f'extra{i}@example.com', f'9{i:010d}')
        r = self.client.get(reverse('api_clientes'), {'por_pagina': 10, 'page': 3}).json()
        self.assertEqual(r['count'], 23)
        self.assertEqual(len(r['results']), 3)

    def test_altera_perfil_e_registra_historico(self):
        url = reverse('api_cliente_perfil', args=[self.maria.ref_gestao])
        r = self.client.patch(url, {'perfil': 'entregador'}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['perfil'], 'entregador')
        self.maria.refresh_from_db()
        self.assertTrue(self.maria.is_entregador)

        h = HistoricoUsuario.objects.get()
        self.assertEqual((h.autor, h.alvo, h.de, h.para), (self.admin, self.maria, 'Cliente', 'Entregador'))

        r = self.client.get(reverse('api_clientes_historico'), {'cliente': self.maria.ref_gestao}).json()
        self.assertEqual(r['count'], 1)
        self.assertEqual(r['results'][0]['autor_nome'], 'Ana')
        self.assertEqual(self.client.get(reverse('api_clientes_historico'), {'cliente': 'lixo'}).json()['count'], 0)

    def test_perfil_invalido_ou_igual_ou_propria_conta_sao_recusados(self):
        url = reverse('api_cliente_perfil', args=[self.maria.ref_gestao])
        self.assertEqual(self.client.patch(url, {'perfil': 'dono'}, format='json').status_code, 400)
        self.assertEqual(self.client.patch(url, {'perfil': 'cliente'}, format='json').status_code, 400)

        propria = reverse('api_cliente_perfil', args=[self.admin.ref_gestao])
        self.assertEqual(self.client.patch(propria, {'perfil': 'cliente'}, format='json').status_code, 400)
        propria = reverse('api_cliente_ativo', args=[self.admin.ref_gestao])
        self.assertEqual(self.client.patch(propria, {'ativo': False}, format='json').status_code, 400)

        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_staff and self.admin.is_active)
        self.assertEqual(HistoricoUsuario.objects.count(), 0)

    def test_referencia_invalida_da_404(self):
        r = self.client.patch(reverse('api_cliente_ativo', args=['adulterada:x:y']), {'ativo': False}, format='json')
        self.assertEqual(r.status_code, 404)

    def test_desativar_bloqueia_login_e_token_ja_emitido(self):
        token = RefreshToken.for_user(self.maria).access_token
        outro = self.client_class()
        outro.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        self.assertEqual(outro.get(reverse('api_eu')).status_code, 200)

        r = self.client.patch(reverse('api_cliente_ativo', args=[self.maria.ref_gestao]), {'ativo': False}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()['ativo'])

        self.assertEqual(outro.get(reverse('api_eu')).status_code, 401)
        r = self.client_class().post(reverse('api_token'), {'username': 'maria@example.com', 'password': 'senha-teste-123'}, format='json')
        self.assertEqual(r.status_code, 401)

        r = self.client.patch(reverse('api_cliente_ativo', args=[self.maria.ref_gestao]), {'ativo': True}, format='json')
        self.assertTrue(r.json()['ativo'])
        self.assertEqual(HistoricoUsuario.objects.count(), 2)


class EstoqueApiTests(APITestCase):
    def setUp(self):
        self.admin = criar('admin@example.com', '11111111111', is_staff=True)
        self.maria = criar('maria@example.com', '22222222222')
        cat = Categoria.objects.create(nome='Bebida')
        self.produto = Produto.objects.create(nome='Suco', descricao='x', preco=Decimal('5.00'), categoria=cat)
        self.url = reverse('api_produto_disponibilidade', args=[self.produto.id])

    def test_alterna_e_define_valor(self):
        self.client.force_authenticate(self.admin)
        self.assertFalse(self.client.post(self.url).json()['disponivel'])
        self.assertTrue(self.client.post(self.url).json()['disponivel'])
        self.assertTrue(self.client.post(self.url, {'disponivel': True}, format='json').json()['disponivel'])
        self.assertFalse(self.client.post(self.url, {'disponivel': False}, format='json').json()['disponivel'])
        self.produto.refresh_from_db()
        self.assertFalse(self.produto.disponivel)

    def test_cliente_e_visitante_nao_alteram(self):
        self.assertEqual(self.client.post(self.url).status_code, 401)
        self.client.force_authenticate(self.maria)
        self.assertEqual(self.client.post(self.url).status_code, 403)
        self.produto.refresh_from_db()
        self.assertTrue(self.produto.disponivel)
