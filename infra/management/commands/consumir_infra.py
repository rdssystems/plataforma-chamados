import logging
import os
import stat
import time
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from infra.telemetria import TAMANHO_MAXIMO, importar

logger = logging.getLogger('infra.fila')
FILA = Path('/var/lib/infra-fila')
CREDENCIAL = Path('/var/lib/infra-credencial/token')


def ler_arquivo(caminho):
    # A fila é compartilhada. Não seguir links nem bloquear em um pipe.
    fd = os.open(caminho, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as arquivo:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError('Arquivo inválido')
        return arquivo.read(TAMANHO_MAXIMO + 1)


class Command(BaseCommand):
    help = 'Consome a fila local de métricas de um único host.'

    def handle(self, **options):
        vistos = set()
        espera = 5
        while True:
            try:
                close_old_connections()
                token = CREDENCIAL.read_text(encoding='ascii').strip()
                arquivos = set(FILA.glob('*.json'))
                vistos.intersection_update(arquivos)
                for caminho in arquivos - vistos:
                    try:
                        importar(ler_arquivo(caminho), token)
                    except (ValueError, RecursionError, FileNotFoundError):
                        logger.warning('infra.amostra.descartada')
                    vistos.add(caminho)
                espera = 5
            except Exception as erro:
                logger.error('infra.fila.indisponivel tipo=%s', type(erro).__name__)
                espera = min(60, espera * 2)
            finally:
                close_old_connections()
            time.sleep(espera)
