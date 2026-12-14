from django.core.files.base import ContentFile
from django.db import models

from .imagens import otimizar_imagem


class Categoria(models.Model):
    nome = models.CharField(max_length=50)

    def __str__(self):
        return self.nome


class Produto(models.Model):
    nome = models.CharField(max_length=100)
    descricao = models.TextField()
    preco = models.DecimalField(max_digits=8, decimal_places=2)

    categoria = models.ForeignKey(
        Categoria,
        on_delete=models.PROTECT,
        related_name='produtos'
    )

    imagem = models.ImageField(upload_to='produtos/', blank=True)
    disponivel = models.BooleanField(default=True)

    def save(self, *args, **kwargs):
        # Foto nova enviada: reduz o tamanho (sem cortar) antes de guardar
        if self.imagem and not self.imagem._committed:
            resultado = otimizar_imagem(self.imagem.file, self.imagem.name)

            if resultado:
                conteudo, nome = resultado
                self.imagem.save(nome, ContentFile(conteudo), save=False)

        super().save(*args, **kwargs)

    def __str__(self):
        return self.nome