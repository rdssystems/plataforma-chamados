import logging
import time

from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections
from django.utils import timezone

from agent.discord import ler_destino, publicar
from infra.alertas import avaliar
from infra.entrega import CREDENCIAL, entregar
from infra.models import Agente

log = logging.getLogger('infra.alertas')


class Command(BaseCommand):
    help = 'Avalia os recursos monitorados e entrega os avisos pendentes.'

    def add_arguments(self, parser):
        parser.add_argument('--teste-discord', action='store_true')
        parser.add_argument('--uma-vez', action='store_true')

    def handle(self, teste_discord, uma_vez, **options):
        if teste_discord:
            destino = ler_destino(CREDENCIAL)
            if not destino:
                raise CommandError('Credencial do Discord ausente ou inválida.')
            codigo, _ = publicar(destino, 'InfraMonitor · Teste de integração',
                                 'ZimaOS · Verificação do canal de alertas. Nenhum incidente foi aberto.',
                                 0x4263A7, timezone.now())
            if codigo not in (200, 204):
                raise CommandError(f'Falha de entrega. Código {codigo}.')
            self.stdout.write('Teste confirmado pelo Discord.')
            return
        proxima = 0
        while True:
            try:
                close_old_connections()
                if time.monotonic() >= proxima:
                    proxima = time.monotonic() + 15
                    for pk in Agente.objects.filter(revogado_em=None).values_list('servidor_id', flat=True):
                        try:
                            avaliar(pk)
                        except Exception as erro:
                            if uma_vez:
                                raise
                            log.error('infra.avaliacao servidor=%s tipo=%s', pk, type(erro).__name__)
                entregar(ler_destino(CREDENCIAL))
            except Exception as erro:
                if uma_vez:
                    raise
                log.error('infra.alertas tipo=%s', type(erro).__name__)
            if uma_vez:
                return
            time.sleep(4)
