"""Redução automática das fotos enviadas pelo administrador (sem cortar nada)."""
from io import BytesIO
from pathlib import PurePath

from PIL import Image, ImageOps

LADO_MAXIMO = 1200       # px no lado maior: mais que isso só pesa, a tela não mostra
TAMANHO_MAXIMO_KB = 400  # fotos menores que isso (e dentro do lado máximo) ficam como vieram
QUALIDADE_JPEG = 85
ORIENTACAO_EXIF = 274    # etiqueta "Orientation" que o celular grava na foto


def otimizar_imagem(arquivo, nome, lado_maximo=LADO_MAXIMO):
    """Reduz uma foto grande mantendo a proporção.

    Devolve (conteudo_em_bytes, novo_nome) ou None quando não há o que fazer: a foto já
    é pequena, é animada (GIF), tem formato que não tratamos ou não pôde ser lida. Nesses
    casos vale o arquivo original.
    """
    try:
        arquivo.seek(0)
        bytes_originais = len(arquivo.read())
        arquivo.seek(0)

        imagem = Image.open(arquivo)

        if imagem.format not in ('JPEG', 'PNG', 'WEBP') or getattr(imagem, 'is_animated', False):
            return None

        grande = max(imagem.size) > lado_maximo
        pesada = bytes_originais / 1024 > TAMANHO_MAXIMO_KB
        girada = imagem.getexif().get(ORIENTACAO_EXIF, 1) not in (0, 1)

        if not (grande or pesada or girada):
            return None

        imagem = ImageOps.exif_transpose(imagem)          # deixa a foto "em pé" como no celular
        imagem.thumbnail((lado_maximo, lado_maximo), Image.LANCZOS)   # só reduz, nunca corta

        tem_transparencia = imagem.mode in ('RGBA', 'LA') or (
            imagem.mode == 'P' and 'transparency' in imagem.info
        )

        saida = BytesIO()
        if tem_transparencia:
            imagem.convert('RGBA').save(saida, format='PNG', optimize=True)
            extensao = '.png'
        else:
            imagem.convert('RGB').save(
                saida, format='JPEG', quality=QUALIDADE_JPEG, optimize=True, progressive=True
            )
            extensao = '.jpg'

        conteudo = saida.getvalue()

        # Se a foto já cabia no limite e o resultado não ficou menor, não vale mexer
        if not (grande or girada) and len(conteudo) >= bytes_originais:
            return None

        return conteudo, PurePath(nome).stem + extensao

    except Exception:
        return None
    finally:
        try:
            arquivo.seek(0)
        except Exception:
            pass
