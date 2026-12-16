import json
import logging
import re
from datetime import datetime, timedelta
from uuid import UUID

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_POST

from .models import Agente, Sinal, hash_token

logger = logging.getLogger(__name__)
RETENCAO = timedelta(days=1)
LIMITE_BYTES = 2048


def _excedeu(chave, limite):
    """Limite por minuto e processo com o cache local padrão."""
    if cache.add(chave, 1, timeout=60):
        return False
    try:
        return cache.incr(chave) > limite
    except ValueError:  # A entrada expirou entre add e incr.
        return False


def validar_evento(dados, agora):
    if not isinstance(dados, dict) or set(dados) != {'event_id', 'sent_at'}:
        raise ValueError
    if not all(isinstance(v, str) for v in dados.values()):
        raise ValueError
    evento = UUID(dados['event_id'])
    if str(evento) != dados['event_id'].lower():
        raise ValueError
    if not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|\+00:00)', dados['sent_at']):
        raise ValueError
    enviado = datetime.fromisoformat(dados['sent_at'])
    if not agora - RETENCAO <= enviado <= agora + timedelta(seconds=30):
        raise ValueError
    return evento, enviado


@csrf_exempt  # Exclusivamente Bearer. Nunca autenticar por cookies ou sessão.
@require_POST
@never_cache
@sensitive_variables('credencial')
def heartbeat(request):
    endereco = request.META.get('REMOTE_ADDR', '')
    if not request.is_secure() and not (settings.DEBUG and endereco in ('127.0.0.1', '::1')):
        return JsonResponse({'erro': 'HTTPS obrigatório.'}, status=403)
    if _excedeu(f'infra:origem:{endereco}', 120):
        return JsonResponse({'erro': 'Aguarde antes de reenviar.'}, status=429)
    credencial = re.fullmatch(r'Bearer ([a-zA-Z0-9_-]{43})', request.headers.get('Authorization', ''))
    if not credencial:
        return JsonResponse({'erro': 'Credencial inválida.'}, status=401)
    digest = hash_token(credencial[1])
    if request.content_type != 'application/json':
        return JsonResponse({'erro': 'Envie JSON.'}, status=415)
    dados = request.read(LIMITE_BYTES + 1)
    if len(dados) > LIMITE_BYTES:
        return JsonResponse({'erro': 'O corpo excede 2048 bytes.'}, status=413)
    with transaction.atomic():
        agente = Agente.objects.select_for_update().filter(token_hash=digest, revogado_em=None).first()
        if not agente:
            return JsonResponse({'erro': 'Credencial inválida.'}, status=401)
        if _excedeu(f'infra:agente:{agente.pk}', 20):
            return JsonResponse({'erro': 'Aguarde antes de reenviar.'}, status=429)
        agora = timezone.now()
        try:
            evento, enviado = validar_evento(json.loads(dados.decode('utf-8')), agora)
        except (ValueError, RecursionError):
            return JsonResponse({'erro': 'Verifique event_id e sent_at em UTC.'}, status=400)
        sinal, novo = Sinal.objects.get_or_create(
            agente=agente, evento=evento, defaults={'enviado_em': enviado},
        )
        if not novo and sinal.enviado_em != enviado:
            return JsonResponse({'erro': 'Evento já registrado com outra data.'}, status=409)
        if novo:
            # O relógio do agente pode estar ligeiramente adiantado. Nunca prolongar o sinal.
            instante = min(enviado, agora)
            if agente.ultimo_sinal is None or instante > agente.ultimo_sinal:
                agente.ultimo_sinal = instante
                agente.save(update_fields=['ultimo_sinal'])
            agente.sinais.filter(enviado_em__lt=agora - RETENCAO).delete()
            logger.info('infra.heartbeat', extra={'agente_id': agente.pk, 'evento_id': str(evento)})
    return JsonResponse({'ok': True, 'novo': novo})
