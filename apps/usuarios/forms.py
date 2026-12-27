from django import forms
from django.forms import ModelForm
from .models import Usuario, Endereco
from .validators import normalizar_cep


class UsuarioForm(ModelForm):
    class Meta:
        model = Usuario
        fields = '__all__'


class UsuarioEditarForm(ModelForm):

    nascimento = forms.DateField(
        required=False,
        input_formats=['%Y-%m-%d'],
        widget=forms.DateInput(
            format='%Y-%m-%d',
            attrs={
                'type': 'date'
            }
        )
    )

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()

        outros = Usuario.objects.filter(email__iexact=email).exclude(pk=self.instance.pk)
        if outros.exists():
            raise forms.ValidationError('Já existe um usuário com este e-mail.')

        return email

    class Meta:
        model = Usuario

        fields = [
            'first_name',
            'last_name',
            'email',
            'nascimento',
        ]

        labels = {
            'first_name': 'Nome',
            'last_name': 'Sobrenome',
            'email': 'E-mail',
            'nascimento': 'Data de nascimento',
        }

        widgets = {
            'first_name': forms.TextInput(
                attrs={
                    'placeholder': 'Digite seu nome'
                }
            ),

            'last_name': forms.TextInput(
                attrs={
                    'placeholder': 'Digite seu sobrenome'
                }
            ),

            'email': forms.EmailInput(
                attrs={
                    'placeholder': 'Digite seu e-mail'
                }
            ),

            'nascimento': forms.DateInput(
                format='%Y-%m-%d',
                attrs={
                    'type': 'date'
                }
            ),
        }


class EnderecoForm(ModelForm):
    # Aceita "59000-000" (com a máscara); o valor salvo tem só os 8 números
    cep = forms.CharField(
        label='CEP',
        required=False,
        max_length=9,
        widget=forms.TextInput(attrs={
            'placeholder': '00000-000',
            'inputmode': 'numeric',
            'maxlength': '9',
            'autocomplete': 'postal-code',
            'data-mask': 'cep',
            'data-cep': '',
        }),
    )

    class Meta:
        model = Endereco

        fields = [
            'cep',
            'rua',
            'numero',
            'cidade',
            'estado',
        ]

    def clean_cep(self):
        return normalizar_cep(self.cleaned_data.get('cep'))