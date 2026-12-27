from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.pedidos.models import Pedido
from apps.produtos.models import Categoria, Produto
from apps.usuarios.models import Endereco

Usuario = get_user_model()


def usuario(email, cpf, **extra):
    return Usuario.objects.create_user(
        username=email, email=email, password='senha-teste-123',
        cpf=cpf, nascimento=date(1990, 1, 1), **extra,
    )


class PaginacaoTests(TestCase):
    def setUp(self):
        self.admin = usuario('a@x.com', '11111111111', is_staff=True)
        self.maria = usuario('m@x.com', '22222222222')
        end = Endereco.objects.create(usuario=self.maria, rua='R', numero='1', cidade='Natal', estado='RN')
        for _ in range(25):
            Pedido.objects.create(usuario=self.maria, endereco=end, valor_total=10)

        self.lanches = Categoria.objects.create(nome='Lanches')
        self.bebidas = Categoria.objects.create(nome='Bebidas')
        for i in range(8):
            Produto.objects.create(nome=f'Burger {i:02d}', preco=Decimal('20'), categoria=self.lanches)
        for i in range(8):
            Produto.objects.create(nome=f'Suco {i:02d}', preco=Decimal('8'), categoria=self.bebidas)

    def test_meus_pedidos_pagina_de_10_em_10(self):
        self.client.force_login(self.maria)
        url = reverse('meus_pedidos')
        self.assertEqual(len(self.client.get(url).context['pedidos']), 10)
        self.assertEqual(len(self.client.get(url, {'pagina': 3}).context['pedidos']), 5)
        # página inválida ou fora do intervalo não quebra
        self.assertEqual(self.client.get(url, {'pagina': 'abc'}).status_code, 200)
        self.assertEqual(len(self.client.get(url, {'pagina': 99}).context['pedidos']), 5)

    def test_painel_mantem_o_filtro_ao_trocar_de_pagina(self):
        self.client.force_login(self.admin)
        r = self.client.get(reverse('painel_pedidos'), {'status': 'Pendente'})
        self.assertEqual(len(r.context['pedidos']), 20)
        self.assertContains(r, 'status=Pendente&amp;pagina=2')

    def test_catalogo_pagina_por_produto_e_agrupa_por_categoria(self):
        r = self.client.get(reverse('produtos'))
        grupos = r.context['categorias_com_produtos']
        self.assertEqual(sum(len(g['produtos']) for g in grupos), 12)
        self.assertEqual([g['categoria'].nome for g in grupos], ['Bebidas', 'Lanches'])
        self.assertEqual(len(grupos[0]['produtos']), 8)
        self.assertEqual(len(grupos[1]['produtos']), 4)

        r2 = self.client.get(reverse('produtos'), {'pagina': 2})
        grupos2 = r2.context['categorias_com_produtos']
        self.assertEqual([g['categoria'].nome for g in grupos2], ['Lanches'])
        self.assertEqual(len(grupos2[0]['produtos']), 4)

    def test_catalogo_nao_faz_uma_consulta_por_categoria(self):
        for i in range(10):
            c = Categoria.objects.create(nome=f'Extra {i}')
            Produto.objects.create(nome=f'Item {i}', preco=Decimal('5'), categoria=c)
        with self.assertNumQueries(3):
            self.client.get(reverse('produtos'))

    def test_catalogo_com_busca_e_categoria(self):
        r = self.client.get(reverse('produtos'), {'buscar': 'burger', 'categoria': self.lanches.id})
        self.assertEqual(sum(len(g['produtos']) for g in r.context['categorias_com_produtos']), 8)

    def test_api_continua_devolvendo_lista_sem_parametros(self):
        api = APIClient()
        api.force_authenticate(self.maria)
        r = api.get(reverse('api_pedidos'))
        self.assertIsInstance(r.json(), list)
        self.assertEqual(len(r.json()), 25)

    def test_api_pagina_quando_pedido(self):
        api = APIClient()
        api.force_authenticate(self.maria)
        r = api.get(reverse('api_pedidos'), {'por_pagina': 10})
        dados = r.json()
        self.assertEqual(dados['count'], 25)
        self.assertEqual(len(dados['results']), 10)
        self.assertIsNotNone(dados['next'])

        r = api.get(reverse('api_produtos'), {'page': 2, 'por_pagina': 10})
        self.assertEqual(len(r.json()['results']), 6)
        self.assertEqual(api.get(reverse('api_produtos'), {'por_pagina': 1000}).json()['count'], 16)
