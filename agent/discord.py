"""Cliente de saída compartilhado pelo monitor e pelo verificador independente."""
import http.client
import json
import math
import re
from pathlib import Path


def ler_destino(arquivo):
    try:
        url = Path(arquivo).read_text(encoding='ascii').strip()
    except (OSError, UnicodeError):
        return None
    match = re.fullmatch(r'https://discord\.com(/api/webhooks/[0-9]{15,22}/[A-Za-z0-9_-]{30,150})', url)
    return match[1] if match else None


def publicar(destino, titulo, detalhe, cor, instante):
    """O retorno é um código HTTP e a espera solicitada. Nunca devolver URL, corpo ou exceção."""
    corpo = {'allowed_mentions': {'parse': []}, 'embeds': [{
        'title': titulo[:256], 'description': detalhe[:2000], 'color': cor,
        'timestamp': instante.isoformat(), 'footer': {'text': 'InfraMonitor'},
    }]}
    conexao = http.client.HTTPSConnection('discord.com', timeout=6)
    try:
        conexao.request('POST', destino + '?wait=true', json.dumps(corpo).encode(),
                        {'Content-Type': 'application/json', 'User-Agent': 'InfraMonitor/1.0'})
        resposta = conexao.getresponse()
        atraso = 0
        if resposta.status == 429:
            try:
                atraso = max(1, math.ceil(float(resposta.getheader('Retry-After', '60'))))
            except (OverflowError, ValueError):
                atraso = 60
        return resposta.status, atraso
    except (OSError, http.client.HTTPException, ValueError):
        return 0, 0
    finally:
        conexao.close()
