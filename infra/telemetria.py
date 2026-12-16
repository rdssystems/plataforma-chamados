"""Validação da fila local. O agente é determinado pela credencial do importador."""
import json
import math
import re
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from .api import validar_evento
from .models import Agente, Amostra, hash_token

RETENCAO = timedelta(days=7)
TAMANHO_MAXIMO = 65536
CAMPOS_BYTES = {'ram_total', 'ram_livre', 'swap_total', 'swap_livre', 'disco_total', 'disco_livre'}
CAMPOS = CAMPOS_BYTES | {'cpu', 'uptime', 'rx', 'tx', 'bateria', 'energia', 'temperaturas', 'containers'}
CAMPOS_CONTAINER = {'nome', 'imagem', 'estado', 'saude', 'cpu', 'ram'}


def numero(valor, maximo, minimo=0, opcional=False):
    if opcional and valor is None:
        return
    if type(valor) not in (int, float) or not minimo <= valor <= maximo or not math.isfinite(valor):
        raise ValueError('Métrica inválida')


def validar(dados):
    if not isinstance(dados, dict) or set(dados) != CAMPOS:
        raise ValueError('Campos de hardware inválidos')
    for nome in CAMPOS_BYTES:
        numero(dados[nome], 2**60)
    for recurso in ('ram', 'swap', 'disco'):
        if dados[recurso + '_livre'] > dados[recurso + '_total']:
            raise ValueError('Capacidade inválida')
    numero(dados['cpu'], 100, opcional=True)
    numero(dados['uptime'], 2**32)
    numero(dados['bateria'], 100, opcional=True)
    numero(dados['energia'], 1, opcional=True)
    for campo in ('rx', 'tx'):
        numero(dados[campo], 2**50, opcional=True)
    temperaturas = dados['temperaturas']
    if not isinstance(temperaturas, dict) or len(temperaturas) > 128:
        raise ValueError('Sensores inválidos')
    for sensor, valor in temperaturas.items():
        if not re.fullmatch(r'CPU|SSD NVMe|Núcleo [0-9]{1,3}', sensor):
            raise ValueError('Sensor desconhecido')
        numero(valor, 150, -40)
    itens = dados['containers']
    if itens is None:
        return
    if not isinstance(itens, list) or len(itens) > 100:
        raise ValueError('Inventário inválido')
    for item in itens:
        if not isinstance(item, dict) or set(item) != CAMPOS_CONTAINER:
            raise ValueError('Campos de container inválidos')
        for campo in ('nome', 'imagem', 'estado'):
            if not isinstance(item[campo], str) or not re.fullmatch(r'[a-zA-Z0-9_./:@+-]{1,200}', item[campo]):
                raise ValueError('Identificação inválida')
        if item['saude'] not in (None, 'healthy', 'unhealthy', 'health: starting'):
            raise ValueError('Saúde inválida')
        numero(item['ram'], 2**60, opcional=True)
        numero(item['cpu'], 100000, opcional=True)


def importar(conteudo, token):
    if len(conteudo) > TAMANHO_MAXIMO:
        raise ValueError('Amostra extensa')
    registro = json.loads(conteudo.decode('utf-8'))
    if not isinstance(registro, dict) or set(registro) != {'event_id', 'sent_at', 'metricas'}:
        raise ValueError('Evento inválido')
    dados = registro.pop('metricas')
    validar(dados)
    agora = timezone.now()
    evento, instante = validar_evento(registro, agora)
    with transaction.atomic():
        agente = Agente.objects.select_for_update().get(token_hash=hash_token(token), revogado_em=None)
        if instante < agente.emitido_em:
            return False
        instante = min(instante, agora)
        _, nova = Amostra.objects.get_or_create(
            agente=agente, evento=evento, defaults={'coletada_em': instante, 'dados': dados},
        )
        if nova and (not agente.ultimo_sinal or instante > agente.ultimo_sinal):
            agente.ultimo_sinal = instante
            agente.save(update_fields=['ultimo_sinal'])
        if nova:
            antigos = list(Amostra.objects.filter(coletada_em__lt=agora - RETENCAO)
                           .order_by('coletada_em').values_list('pk', flat=True)[:200])
            if antigos:
                Amostra.objects.filter(pk__in=antigos).delete()
        return nova
