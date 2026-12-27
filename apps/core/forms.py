from django import forms
from apps.usuarios.models import Usuario
from django.contrib.auth.forms import UserCreationForm
from apps.usuarios.validators import normalizar_cpf

class CadastroForm(UserCreationForm):
    cpf = forms.CharField(label='CPF', max_length=14)
    
    class Meta:
        model = Usuario
        fields = [
            'first_name',
            'last_name',
            'email',
            'cpf',
            'nascimento'
        ]

    def clean_cpf(self):
        return normalizar_cpf(self.cleaned_data['cpf'])
