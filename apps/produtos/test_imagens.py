import shutil
import tempfile
from decimal import Decimal
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image

from apps.produtos.imagens import LADO_MAXIMO, otimizar_imagem
from apps.produtos.models import Categoria, Produto

MEDIA_TESTE = tempfile.mkdtemp()


def foto(largura, altura, formato='JPEG', modo='RGB', **opcoes):
    """Imagem de ruído (difícil de comprimir, então o arquivo fica grande)."""
    base = Image.effect_noise((largura, altura), 80).convert(modo)
    buffer = BytesIO()
    base.save(buffer, format=formato, **opcoes)
    return buffer.getvalue()


@override_settings(MEDIA_ROOT=MEDIA_TESTE)
class ReducaoDeImagemTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA_TESTE, ignore_errors=True)

    def setUp(self):
        self.categoria = Categoria.objects.create(nome='Bebidas')

    def novo_produto(self, conteudo, nome_arquivo='foto.jpg', **extras):
        dados = dict(
            nome='Produto', descricao='teste', preco=Decimal('10.00'), categoria=self.categoria,
            imagem=SimpleUploadedFile(nome_arquivo, conteudo, content_type='image/jpeg'),
        )
        dados.update(extras)
        return Produto.objects.create(**dados)

    def abrir(self, produto):
        produto.imagem.open('rb')
        try:
            imagem = Image.open(BytesIO(produto.imagem.read()))
            imagem.load()
        finally:
            produto.imagem.close()
        return imagem

    def test_foto_grande_e_reduzida_mantendo_a_proporcao(self):
        produto = self.novo_produto(foto(3000, 2000))
        imagem = self.abrir(produto)

        self.assertEqual(max(imagem.size), LADO_MAXIMO)
        self.assertAlmostEqual(imagem.width / imagem.height, 1.5, delta=0.01)   # sem cortar
        self.assertTrue(produto.imagem.name.endswith('.jpg'))

    def test_foto_pequena_fica_exatamente_como_veio(self):
        original = foto(400, 300, quality=60)
        self.assertIsNone(otimizar_imagem(BytesIO(original), 'foto.jpg'))

        produto = self.novo_produto(original)
        produto.imagem.open('rb')
        self.assertEqual(produto.imagem.read(), original)
        produto.imagem.close()

    def test_png_com_transparencia_continua_png(self):
        produto = self.novo_produto(foto(2000, 2000, 'PNG', 'RGBA'), 'logo.png')
        imagem = self.abrir(produto)

        self.assertTrue(produto.imagem.name.endswith('.png'))
        self.assertEqual(imagem.mode, 'RGBA')
        self.assertEqual(max(imagem.size), LADO_MAXIMO)

    def test_rotacao_do_celular_e_respeitada(self):
        exif = Image.Exif()
        exif[274] = 6                                  # "girar 90 graus"
        produto = self.novo_produto(foto(3000, 1000, exif=exif))
        imagem = self.abrir(produto)

        self.assertGreater(imagem.height, imagem.width)   # ficou em pé
        self.assertEqual(max(imagem.size), LADO_MAXIMO)

    def test_arquivo_que_nao_e_imagem_e_guardado_como_veio(self):
        produto = self.novo_produto(b'isto nao e uma imagem')
        self.assertTrue(produto.imagem.name.startswith('produtos/'))

    def test_editar_o_produto_sem_trocar_a_foto_nao_reprocessa(self):
        produto = self.novo_produto(foto(3000, 2000))
        nome_da_foto = produto.imagem.name

        produto = Produto.objects.get(pk=produto.pk)
        produto.nome = 'Outro nome'
        produto.save()

        produto.refresh_from_db()
        self.assertEqual(produto.imagem.name, nome_da_foto)

    def test_produto_sem_foto_continua_funcionando(self):
        produto = Produto.objects.create(
            nome='Sem foto', descricao='x', preco=Decimal('5.00'), categoria=self.categoria,
        )
        self.assertFalse(produto.imagem)
