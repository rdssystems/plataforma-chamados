import ipaddress
import re

from django import forms
from django.contrib.auth import get_user_model
from django.db.models import Q

from config.formularios import FormularioBootstrap
from plataformas.models import Plataforma
from .models import Servidor


class ServidorForm(FormularioBootstrap, forms.ModelForm):
    class Meta:
        model = Servidor
        fields = ['nome', 'host', 'ambiente', 'tipo', 'sistema', 'localizacao', 'descricao',
                  'plataformas', 'leitores']
        widgets = {
            'host': forms.TextInput(attrs={'placeholder': 'Ex. servidor-01 ou 192.168.1.10'}),
            'descricao': forms.Textarea(attrs={'rows': 2}),
            'plataformas': forms.CheckboxSelectMultiple(),
            'leitores': forms.CheckboxSelectMultiple(),
        }
        help_texts = {'descricao': 'Não informe senhas, chaves ou tokens.'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        ativas = Q(ativa=True)
        if self.instance.pk:
            ativas |= Q(servidores=self.instance)
        self.fields['plataformas'].queryset = Plataforma.objects.filter(ativas).distinct()
        self.fields['leitores'].queryset = get_user_model().objects.filter(is_active=True, is_superuser=False)
        self.fields['leitores'].label_from_instance = lambda u: f'{u} (@{u.username})' if u.get_full_name() else u.username

    def clean_host(self):
        host = self.cleaned_data['host'].lower()
        if '%' not in host:
            try:
                return str(ipaddress.ip_address(host))
            except ValueError:
                pass
        rotulos = host.split('.')
        if (all(parte.isdigit() for parte in rotulos)
                or not all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', parte) for parte in rotulos)):
            raise forms.ValidationError('Informe um hostname ou IP válido, sem protocolo, porta ou caminho.')
        return host
