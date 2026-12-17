from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from agent.discord import publicar
from .models import EventoAlerta

CREDENCIAL = '/var/lib/infra-credencial/discord'
CORES = {'normal': 0x168754, 'atencao': 0xE4A11B, 'alto': 0xD66315, 'critico': 0xCF343E}
TITULOS = {'normal': 'Recuperado', 'atencao': 'Atenção', 'alto': 'Alerta', 'critico': 'Crítico'}


def entregar(destino):
    if not destino:
        return
    agora = timezone.now()
    # Um consumidor por instalação. Reservar em transação curta, sem manter o banco preso ao HTTP.
    with transaction.atomic():
        evento = EventoAlerta.objects.select_for_update().filter(
            enviar_em__isnull=False).order_by('pk').first()
        if not evento or evento.enviar_em > agora:
            return
        evento.enviar_em = agora + timedelta(seconds=90)
        evento.tentativas += 1
        evento.save(update_fields=['enviar_em', 'tentativas'])
    inc = evento.incidente
    titulo = f'{TITULOS[evento.nivel]} · {inc.servidor.nome}'
    detalhe = f'{inc.recurso} — {evento.detalhe}'
    if evento.nivel == 'normal':
        minutos = round((evento.criado_em - inc.inicio).total_seconds() / 60)
        detalhe += f'\nDuração do incidente · {minutos} min'
    status, atraso = publicar(destino, titulo, detalhe, CORES[evento.nivel], evento.criado_em)
    evento.enviar_em = None
    if status in (200, 204):
        evento.enviado_em = timezone.now()
        evento.erro = ''
    else:
        evento.erro = f'HTTP {status}' if status else 'Falha de conexão'
        if evento.tentativas < 5 and (not status or status == 429 or status >= 500):
            espera = max(atraso, 15 * 2 ** (evento.tentativas - 1))
            evento.enviar_em = timezone.now() + timedelta(seconds=min(espera, 3600))
    evento.save(update_fields=['enviar_em', 'enviado_em', 'erro'])
