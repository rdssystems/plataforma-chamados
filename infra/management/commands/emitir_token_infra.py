import os
import secrets
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction
from django.views.decorators.debug import sensitive_variables

from infra.models import Agente, Servidor, hash_token


class Command(BaseCommand):
    help = 'Emite a credencial de um servidor em um arquivo novo, fora do projeto.'

    def add_arguments(self, parser):
        parser.add_argument('servidor', type=int)
        parser.add_argument('arquivo', type=Path)

    @sensitive_variables('token')
    def handle(self, servidor, arquivo, **options):
        destino = arquivo.expanduser().resolve()
        if destino.is_relative_to(settings.BASE_DIR.resolve()):
            raise CommandError('Escolha uma pasta privada fora do projeto.')
        criado = False
        try:
            with transaction.atomic():
                host = Servidor.objects.select_for_update().get(pk=servidor)
                if host.agentes.filter(revogado_em__isnull=True).exists():
                    raise CommandError('Revogue a credencial atual antes de emitir outra.')
                token = secrets.token_urlsafe(32)
                Agente.objects.create(servidor=host, token_hash=hash_token(token))
                with open(destino, 'x', encoding='ascii',
                          opener=lambda nome, flags: os.open(nome, flags, 0o600)) as saida:
                    criado = True
                    saida.write(token)
        except Servidor.DoesNotExist:
            raise CommandError('Servidor não encontrado.')
        except (OSError, IntegrityError) as erro:
            if criado:
                destino.unlink(missing_ok=True)
            raise CommandError('Falha na emissão. Verifique o servidor e use um arquivo novo e gravável.') from erro
        self.stdout.write(self.style.SUCCESS('Credencial emitida. Proteja o arquivo e entregue-o somente ao agente.'))
