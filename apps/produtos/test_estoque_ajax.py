from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Categoria, Produto

AJAX = {'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'}


def criar_usuario(email, cpf, **extra):
    return get_user_model().objects.create_user(
        username=email, email=email, password='senha-teste-123',
        cpf=cpf, nascimento=date(1990, 1, 1), **extra,
    )


class EstoqueSemRecarregarTests(TestCase):
    def setUp(self):
        self.admin = criar_usuario('admin@example.com', '11111111111', is_staff=True)
        self.cliente = criar_usuario('cliente@example.com', '22222222222')
        categoria = Categoria.objects.create(nome='Bebida')
        self.produto = Produto.objects.create(
            nome='Caipirinha', descricao='Limão', preco=Decimal('18.00'),
            categoria=categoria, disponivel=True,
        )
        self.url = reverse('produto_alternar_disponibilidade', args=[self.produto.id])

    def test_admin_alterna_e_recebe_json(self):
        self.client.force_login(self.admin)

        resposta = self.client.post(self.url, **AJAX)
        self.produto.refresh_from_db()

        self.assertEqual(resposta.status_code, 200)
        self.assertFalse(self.produto.disponivel)
        dados = resposta.json()
        self.assertTrue(dados['ok'])
        self.assertFalse(dados['disponivel'])
        self.assertIn('esgotado', dados['mensagem'])

        resposta = self.client.post(self.url, **AJAX)
        self.produto.refresh_from_db()
        self.assertTrue(self.produto.disponivel)
        self.assertTrue(resposta.json()['disponivel'])

    def test_ajax_nao_deixa_mensagem_pendente(self):
        self.client.force_login(self.admin)
        self.client.post(self.url, **AJAX)
        resposta = self.client.get(reverse('produto_gerenciar'))
        self.assertNotContains(resposta, 'foi marcado como esgotado')

    def test_sem_javascript_redireciona_com_mensagem(self):
        self.client.force_login(self.admin)

        resposta = self.client.post(self.url, follow=True)

        self.assertRedirects(resposta, reverse('produto_gerenciar'))
        self.assertContains(resposta, 'foi marcado como esgotado')

    def test_cliente_ajax_recebe_403_e_nada_muda(self):
        self.client.force_login(self.cliente)

        resposta = self.client.post(self.url, **AJAX)
        self.produto.refresh_from_db()

        self.assertEqual(resposta.status_code, 403)
        self.assertFalse(resposta.json()['ok'])
        self.assertTrue(self.produto.disponivel)

    def test_cliente_sem_ajax_vai_para_o_inicio(self):
        self.client.force_login(self.cliente)
        resposta = self.client.post(self.url)
        self.assertRedirects(resposta, reverse('index'))

    def test_visitante_ajax_recebe_401_com_login_url(self):
        resposta = self.client.post(self.url, **AJAX)
        self.assertEqual(resposta.status_code, 401)
        self.assertIn('login_url', resposta.json())

    def test_get_nao_altera_estoque(self):
        self.client.force_login(self.admin)
        self.client.get(self.url)
        self.produto.refresh_from_db()
        self.assertTrue(self.produto.disponivel)

    def test_pagina_usa_o_javascript_de_acoes(self):
        self.client.force_login(self.admin)
        resposta = self.client.get(reverse('produto_gerenciar'))
        self.assertContains(resposta, 'data-ajax="disponibilidade"')
        self.assertContains(resposta, 'js/acoes.js')
