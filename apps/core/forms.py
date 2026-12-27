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

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()

        if Usuario.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('Já existe um usuário com este e-mail.')

        return email

    def clean_cpf(self):
        return normalizar_cpf(self.cleaned_data['cpf'])
