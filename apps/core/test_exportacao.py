from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.core.exportacao import Secao, resposta_csv
from apps.pedidos.models import Pedido
from apps.usuarios.models import Endereco

Usuario = get_user_model()


class ExportacaoRelatoriosTests(TestCase):
    def setUp(self):
        self.admin = Usuario.objects.create_user(
            username='a@x.com', email='a@x.com', password='senha-teste-123',
            cpf='11111111111', nascimento=date(1990, 1, 1), is_staff=True,
        )
        # nome com fórmula: o CSV não pode deixar o Excel executá-la
        self.cliente = Usuario.objects.create_user(
            username='c@x.com', email='c@x.com', password='senha-teste-123',
            cpf='22222222222', nascimento=date(1990, 1, 1), first_name='=HYPERLINK("x")',
        )
        end = Endereco.objects.create(usuario=self.cliente, rua='R', numero='1', cidade='Natal', estado='RN')
        Pedido.objects.create(usuario=self.cliente, endereco=end, valor_total=40, forma_pagamento='Pix')

    def test_csv_e_pdf_de_sig_e_sad(self):
        self.client.force_login(self.admin)
        for app in ('sig', 'sad'):
            csv = self.client.get(reverse(f'{app}_exportar', args=['csv']))
            self.assertEqual(csv.status_code, 200)
            self.assertIn('text/csv', csv['Content-Type'])
            self.assertIn(f'relatorio-{app}-', csv['Content-Disposition'])
            self.assertTrue(csv.content.startswith('\ufeff'.encode()))

            pdf = self.client.get(reverse(f'{app}_exportar', args=['pdf']))
            self.assertEqual(pdf.status_code, 200)
            self.assertEqual(pdf['Content-Type'], 'application/pdf')
            self.assertTrue(pdf.content.startswith(b'%PDF'))

    def test_csv_do_sig_traz_os_numeros(self):
        self.client.force_login(self.admin)
        texto = self.client.get(reverse('sig_exportar', args=['csv'])).content.decode('utf-8-sig')
        self.assertIn('Faturamento (R$);40,00', texto)
        self.assertIn('Pix;1;40,00', texto)

    def test_formato_invalido_da_404(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse('sig_exportar', args=['xls'])).status_code, 404)

    def test_so_staff_exporta(self):
        for app in ('sig', 'sad'):
            url = reverse(f'{app}_exportar', args=['csv'])
            self.assertEqual(self.client.get(url).status_code, 302)   # anônimo
            self.client.force_login(self.cliente)
            self.assertEqual(self.client.get(url).status_code, 302)   # cliente comum
            self.client.logout()

    def test_botoes_aparecem_nos_paineis(self):
        self.client.force_login(self.admin)
        for app in ('sig', 'sad'):
            r = self.client.get(reverse(f'{app}_dashboard'))
            self.assertContains(r, reverse(f'{app}_exportar', args=['csv']))
            self.assertContains(r, reverse(f'{app}_exportar', args=['pdf']))

    def test_csv_neutraliza_formula_mas_mantem_numero_negativo(self):
        resposta = resposta_csv('T', [Secao('S', ['Nome', 'Valor'], [['=1+1', -5], ['@x', '+a']])], 'teste')
        texto = resposta.content.decode('utf-8-sig')
        self.assertIn("'=1+1;-5", texto)
        self.assertIn("'@x;'+a", texto)

    def test_csv_vazio_mostra_sem_dados(self):
        resposta = resposta_csv('T', [Secao('S', ['A'], [])], 'teste')
        self.assertIn('Sem dados', resposta.content.decode('utf-8-sig'))
