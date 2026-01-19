from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.forms import UserCreationForm
from .models import Agendamento

class AgendamentoForm(forms.ModelForm):
    data_agendamento = forms.DateTimeField(
        widget=forms.DateTimeInput(attrs={'type': 'datetime-local'}),
        input_formats=['%Y-%m-%dT%H:%M'],
        label='Data e horário do Agendamento'
    )

    class Meta:
        model = Agendamento
        fields = ['data_agendamento']


class CriarUsuarioForm(forms.Form):
    username = forms.CharField(
        max_length=150,
        label='Nome de Usuário',
        widget=forms.TextInput(attrs={
            'class': 'form-input',
            'placeholder': 'Digite o nome de usuário',
            'required': True
        })
    )
    email = forms.EmailField(
        label='E-mail',
        widget=forms.EmailInput(attrs={
            'class': 'form-input',
            'placeholder': 'Digite o e-mail',
            'required': True
        })
    )
    senha = forms.CharField(
        label='Senha',
        widget=forms.PasswordInput(attrs={
            'class': 'form-input',
            'placeholder': 'Digite a senha',
            'required': True
        }),
        min_length=8,
        help_text='Mínimo de 8 caracteres'
    )
    confirmar_senha = forms.CharField(
        label='Confirmar Senha',
        widget=forms.PasswordInput(attrs={
            'class': 'form-input',
            'placeholder': 'Confirme a senha',
            'required': True
        })
    )
    is_staff = forms.BooleanField(
        label='Funcionário (Staff)',
        required=False,
        widget=forms.CheckboxInput(attrs={
            'class': 'form-checkbox'
        }),
        help_text='Acesso a Agendar e Agendamentos'
    )
    is_superuser = forms.BooleanField(
        label='Administrador',
        required=False,
        widget=forms.CheckboxInput(attrs={
            'class': 'form-checkbox'
        }),
        help_text='Acesso total ao sistema (Home, Calendário, Financeiro, Configurações)'
    )

    def clean_username(self):
        username = self.cleaned_data.get('username')
        if User.objects.filter(username=username).exists():
            raise forms.ValidationError('Este nome de usuário já está em uso.')
        return username

    def clean_email(self):
        email = self.cleaned_data.get('email')
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError('Este e-mail já está cadastrado.')
        return email

    def clean(self):
        cleaned_data = super().clean()
        senha = cleaned_data.get('senha')
        confirmar_senha = cleaned_data.get('confirmar_senha')

        if senha and confirmar_senha:
            if senha != confirmar_senha:
                raise forms.ValidationError({
                    'confirmar_senha': 'As senhas não coincidem.'
                })

        return cleaned_data
