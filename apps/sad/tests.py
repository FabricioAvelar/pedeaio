from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.pedidos.models import Pedido, ItemPedido, HistoricoStatus
from apps.produtos.models import Categoria, Produto
from apps.sad.services import cardapio, clientes, demanda, entregas
from apps.usuarios.models import Usuario, Endereco


class BaseSadTest(TestCase):
    def setUp(self):
        self.staff = self.novo_usuario('dono@exemplo.com', '11111111111', is_staff=True)
        self.maria = self.novo_usuario('maria@exemplo.com', '22222222222')
        self.joao = self.novo_usuario('joao@exemplo.com', '33333333333')

        self.endereco = Endereco.objects.create(
            usuario=self.maria, rua='Rua A', numero='1', cidade='Ceará-Mirim', estado='RN',
        )
        categoria = Categoria.objects.create(nome='Lanches')
        self.burger = self.novo_produto('X-Burger', '20.00', categoria)
        self.suco = self.novo_produto('Suco de caju', '5.00', categoria)
        self.pastel = self.novo_produto('Pastel', '6.00', categoria)

    def novo_usuario(self, email, cpf, **extras):
        return Usuario.objects.create_user(
            username=email, email=email, password='Senha@12345',
            cpf=cpf, nascimento='1995-01-01', **extras,
        )

    def novo_produto(self, nome, preco, categoria):
        return Produto.objects.create(
            nome=nome, descricao='teste', preco=Decimal(preco),
            categoria=categoria, imagem='produtos/x.jpg',
        )

    def novo_pedido(self, usuario, itens, dias_atras=1, status='Entregue', hora=None):
        """itens: lista de (produto, quantidade). dias_atras e hora ajustam o criado_em."""
        valor = sum((p.preco * q for p, q in itens), Decimal('0.00'))
        pedido = Pedido.objects.create(
            usuario=usuario, endereco=self.endereco, valor_total=valor, status=status,
        )
        for produto, qtd in itens:
            ItemPedido.objects.create(
                pedido=pedido, produto=produto, quantidade=qtd, preco_unitario=produto.preco,
            )

        momento = timezone.localtime(timezone.now() - timedelta(days=dias_atras))
        if hora is not None:
            momento = momento.replace(hour=hora, minute=30, second=0, microsecond=0)
        # criado_em é auto_now_add: só o update() consegue mudar
        Pedido.objects.filter(pk=pedido.pk).update(criado_em=momento)
        return pedido


class CardapioTests(BaseSadTest):
    def linha(self, resultado, nome):
        return next(l for l in resultado['linhas'] if l['produto'] == nome)

    def test_classifica_pela_curva_abc_e_recomenda(self):
        self.novo_pedido(self.maria, [(self.burger, 10), (self.suco, 3)])
        r = cardapio.analise()

        burger = self.linha(r, 'X-Burger')
        suco = self.linha(r, 'Suco de caju')
        pastel = self.linha(r, 'Pastel')

        self.assertEqual(burger['classe'], 'A')
        self.assertEqual(burger['acao'], 'Destaque')
        self.assertEqual(suco['classe'], 'C')
        self.assertEqual(suco['acao'], 'Promover')
        self.assertEqual(pastel['classe'], '—')
        self.assertEqual(pastel['acao'], 'Revisar')
        self.assertEqual(r['resumo'], {'destaque': 1, 'manter': 0, 'promover': 1, 'revisar': 1})

    def test_ignora_cancelados_e_vendas_fora_do_periodo(self):
        self.novo_pedido(self.maria, [(self.pastel, 5)], status='Cancelado')
        self.novo_pedido(self.maria, [(self.pastel, 5)], dias_atras=40)
        r = cardapio.analise()

        pastel = self.linha(r, 'Pastel')
        self.assertEqual(pastel['qtd'], 0)
        self.assertEqual(pastel['acao'], 'Revisar')

    def test_campeao_indisponivel_pede_reposicao(self):
        self.novo_pedido(self.maria, [(self.burger, 10)])
        self.burger.disponivel = False
        self.burger.save()

        burger = self.linha(cardapio.analise(), 'X-Burger')
        self.assertEqual(burger['acao'], 'Destaque')
        self.assertIn('repor', burger['observacao'].lower())

    def test_sem_nenhuma_venda_nao_quebra(self):
        r = cardapio.analise()
        self.assertEqual(r['resumo']['revisar'], 3)


class DemandaTests(BaseSadTest):
    def criar_pedidos_no_mesmo_horario(self, por_data):
        # 3, 10, 17 e 24 dias atrás caem no mesmo dia da semana
        for dias in (3, 10, 17, 24):
            for _ in range(por_data):
                self.novo_pedido(self.maria, [(self.pastel, 1)], dias_atras=dias, hora=19)

    def test_identifica_o_pico(self):
        self.criar_pedidos_no_mesmo_horario(1)
        r = demanda.analise()

        self.assertEqual(r['total'], 4)
        self.assertEqual(r['hora_pico'], 19)
        self.assertEqual(r['por_hora'][19], 4)
        self.assertEqual(len(r['picos']), 1)
        self.assertEqual(r['picos'][0]['hora'], 19)
        self.assertEqual(r['picos'][0]['pedidos'], 4)
        self.assertGreaterEqual(r['picos'][0]['entregadores'], 1)

    def test_capacidade_define_o_numero_de_entregadores(self):
        self.criar_pedidos_no_mesmo_horario(2)   # 8 pedidos no mesmo dia da semana e hora

        # média semanal = 8 / (30/7) = 1,87
        self.assertEqual(demanda.analise(capacidade=1)['picos'][0]['entregadores'], 2)
        self.assertEqual(demanda.analise(capacidade=3)['picos'][0]['entregadores'], 1)

    def test_ignora_cancelados(self):
        self.novo_pedido(self.maria, [(self.pastel, 1)], status='Cancelado', hora=19)
        r = demanda.analise()
        self.assertEqual(r['total'], 0)
        self.assertIsNone(r['hora_pico'])
        self.assertEqual(r['picos'], [])


class ClientesTests(BaseSadTest):
    def test_segmenta_e_ordena_a_lista_por_valor_gasto(self):
        ana = self.novo_usuario('ana@exemplo.com', '44444444444')
        self.novo_usuario('carlos@exemplo.com', '55555555555')   # nunca comprou

        self.novo_pedido(self.maria, [(self.pastel, 1)], dias_atras=5)     # ativa
        self.novo_pedido(self.joao, [(self.burger, 1)], dias_atras=45)     # em risco (R$ 20)
        self.novo_pedido(ana, [(self.burger, 5)], dias_atras=90)           # inativa (R$ 100)

        r = clientes.analise()

        self.assertEqual(r['resumo'], {'ativos': 1, 'em_risco': 1, 'inativos': 1})
        self.assertEqual(r['a_reativar'], 2)
        self.assertEqual(r['nunca_compraram'], 1)
        self.assertEqual([c['email'] for c in r['lista']], ['ana@exemplo.com', 'joao@exemplo.com'])
        self.assertEqual(r['lista'][0]['segmento'], 'Inativo')
        self.assertEqual(r['lista'][1]['segmento'], 'Em risco')

    def test_staff_e_entregador_nao_entram_na_analise(self):
        entregador = self.novo_usuario('moto@exemplo.com', '66666666666', is_entregador=True)
        self.novo_pedido(self.staff, [(self.pastel, 1)], dias_atras=90)
        self.novo_pedido(entregador, [(self.pastel, 1)], dias_atras=90)

        r = clientes.analise()
        self.assertEqual(r['a_reativar'], 0)
        # só maria e joao (sem compras) contam como "nunca compraram"
        self.assertEqual(r['nunca_compraram'], 2)

    def test_pedido_cancelado_nao_conta_como_compra(self):
        self.novo_pedido(self.maria, [(self.pastel, 1)], status='Cancelado')
        r = clientes.analise()
        self.assertEqual(r['resumo']['ativos'], 0)
        self.assertEqual(r['nunca_compraram'], 2)


class EntregasTests(BaseSadTest):
    def registrar_historico(self, pedido, minutos_por_status):
        base = timezone.now() - timedelta(hours=2)
        for status, minutos in minutos_por_status:
            h = HistoricoStatus.objects.create(pedido=pedido, status=status, alterado_por=self.staff)
            HistoricoStatus.objects.filter(pk=h.pk).update(criado_em=base + timedelta(minutes=minutos))

    def test_calcula_tempo_por_etapa_e_aponta_o_gargalo(self):
        pedido = self.novo_pedido(self.maria, [(self.pastel, 1)])
        self.registrar_historico(pedido, [
            ('Preparando', 0),
            ('Pronto para entrega', 30),    # preparo: 30 min (meta 20)
            ('Saiu para entrega', 35),      # espera: 5 min (meta 10)
            ('Entregue', 50),               # rota: 15 min (meta 25)
        ])

        etapas, gargalo = entregas.gargalos()
        por_nome = {e['etapa']: e for e in etapas}

        self.assertEqual(gargalo, 'Preparo')
        self.assertEqual(por_nome['Preparo']['minutos'], 30.0)
        self.assertTrue(por_nome['Preparo']['acima'])
        self.assertTrue(por_nome['Preparo']['gargalo'])
        self.assertEqual(por_nome['Preparo']['excesso_pct'], 50)
        self.assertFalse(por_nome['Espera pelo entregador']['acima'])
        self.assertFalse(por_nome['Rota até o cliente']['acima'])

    def test_sem_historico_nao_quebra(self):
        etapas, gargalo = entregas.gargalos()
        self.assertIsNone(gargalo)
        self.assertTrue(all(e['situacao'] == 'Sem dados' for e in etapas))

    def test_taxa_de_cancelamento_e_alerta(self):
        for _ in range(3):
            self.novo_pedido(self.maria, [(self.pastel, 1)])
        self.novo_pedido(self.maria, [(self.pastel, 1)], status='Cancelado')

        r = entregas.cancelamento()
        self.assertEqual(r['total'], 4)
        self.assertEqual(r['cancelados'], 1)
        self.assertEqual(r['taxa_pct'], 25.0)
        self.assertTrue(r['alerta'])

    def test_sem_pedidos_nao_gera_alerta(self):
        r = entregas.cancelamento()
        self.assertEqual(r['taxa_pct'], 0)
        self.assertFalse(r['alerta'])


class PaginaSadTests(BaseSadTest):
    def test_visitante_e_cliente_sao_redirecionados(self):
        url = reverse('sad_dashboard')
        self.assertEqual(self.client.get(url).status_code, 302)

        self.client.force_login(self.maria)
        self.assertEqual(self.client.get(url).status_code, 302)

    def test_staff_ve_a_pagina_mesmo_sem_dados(self):
        self.client.force_login(self.staff)
        r = self.client.get(reverse('sad_dashboard'))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'SAD')

    def test_staff_ve_recomendacoes_com_dados(self):
        self.novo_pedido(self.maria, [(self.burger, 10), (self.suco, 3)], hora=19)
        self.client.force_login(self.staff)
        r = self.client.get(reverse('sad_dashboard'))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'X-Burger')
        self.assertContains(r, 'Destaque')
