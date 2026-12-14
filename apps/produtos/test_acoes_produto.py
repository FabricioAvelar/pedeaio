from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.favoritos.models import Favorito
from apps.produtos.models import Categoria, Produto
from apps.usuarios.models import Usuario


class AcoesDoProdutoTests(TestCase):
    """Os botões de carrinho e favorito vêm de um parcial usado no catálogo e no detalhe."""

    def setUp(self):
        self.usuario = Usuario.objects.create_user(
            username='maria@exemplo.com', email='maria@exemplo.com', password='Senha@12345',
            cpf='12345678901', nascimento='2000-05-20',
        )
        categoria = Categoria.objects.create(nome='Bebidas')
        self.favorito = self.novo_produto('Caipirinha', categoria)
        self.comum = self.novo_produto('Suco', categoria)
        Favorito.objects.create(usuario=self.usuario, produto=self.favorito)

    def novo_produto(self, nome, categoria):
        return Produto.objects.create(
            nome=nome, descricao='teste', preco=Decimal('10.00'),
            categoria=categoria, imagem='produtos/x.jpg',
        )

    def test_catalogo_marca_so_o_produto_favoritado(self):
        self.client.force_login(self.usuario)
        r = self.client.get(reverse('produtos'))
        self.assertContains(r, 'btn-favorito ativo', count=1)
        self.assertContains(r, 'bi-heart-fill', count=1)
        self.assertContains(r, 'Remover dos favoritos', count=1)
        self.assertContains(r, 'Adicionar aos favoritos', count=1)

    def test_detalhe_do_favorito_aparece_marcado(self):
        self.client.force_login(self.usuario)
        r = self.client.get(reverse('produto_detalhes', args=[self.favorito.id]))
        self.assertContains(r, 'btn-favorito ativo', count=1)
        self.assertContains(r, 'bi-heart-fill', count=1)

    def test_detalhe_de_produto_comum_nao_aparece_marcado(self):
        self.client.force_login(self.usuario)
        r = self.client.get(reverse('produto_detalhes', args=[self.comum.id]))
        self.assertNotContains(r, 'btn-favorito ativo')
        self.assertNotContains(r, 'bi-heart-fill')
        self.assertContains(r, 'Adicionar aos favoritos', count=1)

    def test_visitante_ve_links_para_o_login_nos_dois_botoes(self):
        r = self.client.get(reverse('produtos'))
        self.assertNotContains(r, 'data-ajax=')
        self.assertContains(r, 'Entre para favoritar', count=2)

    def test_catalogo_e_detalhe_usam_o_mesmo_parcial(self):
        self.client.force_login(self.usuario)
        for url in (reverse('produtos'), reverse('produto_detalhes', args=[self.comum.id])):
            r = self.client.get(url)
            self.assertTemplateUsed(r, 'partials/acoes_produto.html')
