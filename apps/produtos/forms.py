
from django import forms
from django.forms import ModelForm
from .models import Produto, Categoria


class ProdutoForm(ModelForm):
    class Meta:
        model = Produto
        fields = [
            'nome',
            'descricao',
            'preco',
            'categoria',
            'imagem',
            'disponivel'
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        campos_obrigatorios = [
            'nome',
            'descricao',
            'preco',
            'categoria'
        ]

        for campo in campos_obrigatorios:
            self.fields[campo].required = True

        self.fields['imagem'].required = False
        self.fields['disponivel'].required = False


class CategoriaForm(ModelForm):
    class Meta:
        model = Categoria
        fields = ['nome']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['nome'].required = True
