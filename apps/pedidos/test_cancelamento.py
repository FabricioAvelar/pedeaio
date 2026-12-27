from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.pedidos.models import HistoricoStatus, Pedido
from apps.usuarios.models import Endereco

Usuario = get_user_model()


def criar_usuario(email, cpf, **extra):
    return Usuario.objects.create_user(
        username=email, email=email, password='senha-teste-123',
        cpf=cpf, nascimento=date(1990, 1, 1), first_name='Fulano', **extra,
    )


class Base(TestCase):
    def setUp(self):
        self.admin = criar_usuario('admin@example.com', '11111111111', is_staff=True)
        self.maria = criar_usuario('maria@example.com', '22222222222')
        self.jose = criar_usuario('jose@example.com', '33333333333')
        self.endereco = Endereco.objects.create(
            usuario=self.maria, rua='Rua A', numero='1', cidade='Ceará-Mirim', estado='RN'
        )

    def pedido(self, **extra):
        return Pedido.objects.create(
            usuario=self.maria, endereco=self.endereco, valor_total=50, **extra
        )


class CancelamentoPeloClienteTests(Base):
    def test_cliente_cancela_pedido_pendente(self):
        p = self.pedido(forma_pagamento='Dinheiro')
        self.client.force_login(self.maria)

        r = self.client.post(reverse('pedido_cancelar', args=[p.id]), follow=True)

        p.refresh_from_db()
        self.assertEqual(p.status, 'Cancelado')
        self.assertEqual(p.reembolso, '')
        self.assertContains(r, 'Pedido cancelado.')
        self.assertTrue(HistoricoStatus.objects.filter(pedido=p, status='Cancelado', alterado_por=self.maria).exists())

    def test_botao_aparece_so_enquanto_pendente(self):
        p = self.pedido()
        self.client.force_login(self.maria)
        self.assertContains(self.client.get(reverse('pedido_detalhes', args=[p.id])), 'Cancelar pedido')

        p.status = 'Preparando'
        p.save()
        self.assertNotContains(self.client.get(reverse('pedido_detalhes', args=[p.id])), 'Cancelar pedido')

    def test_nao_cancela_depois_que_a_cozinha_comecou(self):
        for status in ('Preparando', 'Pronto para entrega', 'Saiu para entrega', 'Entregue'):
            p = self.pedido(status=status)
            self.client.force_login(self.maria)
            r = self.client.post(reverse('pedido_cancelar', args=[p.id]), follow=True)
            p.refresh_from_db()
            self.assertEqual(p.status, status)
            self.assertContains(r, 'não pode mais ser cancelado')

    def test_nao_cancela_pedido_de_outra_pessoa(self):
        p = self.pedido()
        self.client.force_login(self.jose)
        self.assertEqual(self.client.post(reverse('pedido_cancelar', args=[p.id])).status_code, 404)
        p.refresh_from_db()
        self.assertEqual(p.status, 'Pendente')

    def test_cancelar_exige_post(self):
        p = self.pedido()
        self.client.force_login(self.maria)
        self.assertEqual(self.client.get(reverse('pedido_cancelar', args=[p.id])).status_code, 405)

    def test_api_cancela_e_respeita_as_mesmas_regras(self):
        api = APIClient()
        api.force_authenticate(self.maria)
        p = self.pedido()

        r = api.post(reverse('api_pedido_cancelar', args=[p.id]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['status'], 'Cancelado')

        andamento = self.pedido(status='Preparando')
        self.assertEqual(api.post(reverse('api_pedido_cancelar', args=[andamento.id])).status_code, 400)

        api.force_authenticate(self.jose)
        self.assertEqual(api.post(reverse('api_pedido_cancelar', args=[andamento.id])).status_code, 404)


class ReembolsoPixTests(Base):
    def test_pix_pago_cancelado_fica_com_reembolso_pendente(self):
        p = self.pedido(forma_pagamento='Pix', pago=True)
        self.client.force_login(self.maria)
        r = self.client.post(reverse('pedido_cancelar', args=[p.id]), follow=True)

        p.refresh_from_db()
        self.assertEqual(p.reembolso, 'Pendente')
        self.assertContains(r, 'a loja fará o reembolso')
        self.assertContains(r, 'Reembolso do Pix em andamento')

    def test_pix_nao_pago_ou_outra_forma_nao_gera_reembolso(self):
        for extra in ({'forma_pagamento': 'Pix'}, {'forma_pagamento': 'Cartão'}, {}):
            p = self.pedido(**extra)
            p.mudar_status('Cancelado', self.maria)
            self.assertEqual(p.reembolso, '', extra)

    def test_admin_cancelando_tambem_gera_reembolso(self):
        p = self.pedido(forma_pagamento='Pix', pago=True, status='Preparando')
        self.client.force_login(self.admin)
        self.client.post(reverse('painel_alterar_status', args=[p.id]), {'status': 'Cancelado'})
        p.refresh_from_db()
        self.assertEqual(p.reembolso, 'Pendente')

    def test_admin_confirma_o_reembolso_uma_vez(self):
        p = self.pedido(forma_pagamento='Pix', pago=True)
        p.mudar_status('Cancelado', self.maria)
        self.client.force_login(self.admin)

        painel = self.client.get(reverse('painel_pedido', args=[p.id]))
        self.assertContains(painel, 'Marcar reembolso como feito')
        lista = self.client.get(reverse('painel_pedidos'), {'reembolso': 'pendente'})
        self.assertContains(lista, f'#{p.id}')

        self.client.post(reverse('painel_confirmar_reembolso', args=[p.id]))
        p.refresh_from_db()
        self.assertEqual(p.reembolso, 'Feito')
        self.assertIsNotNone(p.reembolso_em)

        r = self.client.post(reverse('painel_confirmar_reembolso', args=[p.id]), follow=True)
        self.assertContains(r, 'não tem reembolso pendente')

        self.assertNotContains(
            self.client.get(reverse('painel_pedidos'), {'reembolso': 'pendente'}), f'#{p.id}'
        )

    def test_cliente_comum_nao_confirma_reembolso(self):
        p = self.pedido(forma_pagamento='Pix', pago=True)
        p.mudar_status('Cancelado', self.maria)
        self.client.force_login(self.maria)
        self.client.post(reverse('painel_confirmar_reembolso', args=[p.id]))
        p.refresh_from_db()
        self.assertEqual(p.reembolso, 'Pendente')


class MudancaDeStatusSegura(Base):
    def test_copia_desatualizada_nao_sobrescreve_outra_mudanca(self):
        p = self.pedido()
        copia_a = Pedido.objects.get(pk=p.pk)
        copia_b = Pedido.objects.get(pk=p.pk)

        copia_a.mudar_status('Preparando', self.admin)

        with self.assertRaisesMessage(ValueError, 'já mudou'):
            copia_b.mudar_status('Cancelado', self.maria)

        p.refresh_from_db()
        self.assertEqual(p.status, 'Preparando')
        self.assertEqual(copia_b.status, 'Preparando')   # a cópia se atualiza para mostrar o estado real
        self.assertEqual(HistoricoStatus.objects.filter(pedido=p, status='Cancelado').count(), 0)

    def test_cliente_e_admin_ao_mesmo_tempo_nao_cancelam_pedido_em_preparo(self):
        p = self.pedido()
        # o admin começa o preparo...
        Pedido.objects.get(pk=p.pk).mudar_status('Preparando', self.admin)
        # ...e o clique de cancelar do cliente chega depois, com a página antiga
        self.client.force_login(self.maria)
        self.client.post(reverse('pedido_cancelar', args=[p.id]))
        p.refresh_from_db()
        self.assertEqual(p.status, 'Preparando')

    def test_transicao_invalida_continua_recusada(self):
        p = self.pedido()
        with self.assertRaises(ValueError):
            p.mudar_status('Entregue', self.admin)
