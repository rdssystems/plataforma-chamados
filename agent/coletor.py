"""Coletor local Linux. Sem rede IP, sem credenciais de aplicação e sem servidor HTTP."""
import http.client
import json
import logging
import re
import shutil
import socket
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

HOST = Path('/host')
FILA = Path('/var/lib/infra-fila')
PERIODO = 60
MAX_FILA = 60
CONTAINERS = '/v1.41/containers/'
logger = logging.getLogger('coletor')


class DockerLocal(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(3)
        self.sock.connect('/var/run/docker.sock')


def leitura_docker(recurso):
    if not (recurso == 'json?all=1' or re.fullmatch(r'[0-9a-f]{64}/stats\?stream=false&one-shot=true', recurso)):
        raise ValueError('Consulta não permitida')
    cliente = DockerLocal('localhost')
    try:
        cliente.request('GET', CONTAINERS + recurso)
        resposta = cliente.getresponse()
        if resposta.status != 200:
            raise OSError('Docker indisponível')
        return json.loads(resposta.read(4 * 1024 * 1024))
    finally:
        cliente.close()


def uso_container(dados, anterior):
    cpu = dados.get('cpu_stats', {})
    total = cpu.get('system_cpu_usage')
    uso = cpu.get('cpu_usage', {}).get('total_usage')
    nucleos = cpu.get('online_cpus')
    percentual = None
    if anterior and total and uso is not None and nucleos:
        dt, du = total - anterior[0], uso - anterior[1]
        if dt > 0 and du >= 0:
            percentual = round(100 * du * nucleos / dt, 2)
    memoria = dados.get('memory_stats', {})
    ram = memoria.get('usage')
    cache = memoria.get('stats', {}).get('inactive_file', 0)
    if ram is not None and 0 <= cache < ram:
        ram -= cache
    proximo = (total, uso) if total and uso is not None else None
    return percentual, ram, proximo


def inventario(anteriores):
    lista = []
    atuais = {}
    inicio = time.monotonic()
    for item in leitura_docker('json?all=1')[:100]:
        nome = item['Names'][0].lstrip('/')
        estado = item['State']
        cpu = ram = None
        if estado == 'running' and time.monotonic() - inicio < 20:
            try:
                chave = item['Id']
                dados = leitura_docker(chave + '/stats?stream=false&one-shot=true')
                cpu, ram, atuais[chave] = uso_container(dados, anteriores.get(chave))
            except (OSError, ValueError, http.client.HTTPException):
                logger.warning('docker.stats.indisponivel')
        saude = re.search(r'\((healthy|unhealthy|health: starting)\)', item.get('Status', ''))
        lista.append({'nome': nome, 'imagem': item['Image'][:200], 'estado': estado,
                      'saude': saude[1] if saude else None, 'cpu': cpu, 'ram': ram})
    return sorted(lista, key=lambda c: c['nome']), atuais


def ler(caminho, tipo=int):
    try:
        return tipo(caminho.read_text().strip())
    except (OSError, ValueError):
        return None


def sensores(base):
    resposta = {}
    for pasta in (base / 'hwmon').glob('hwmon*'):
        nome = ler(pasta / 'name', str)
        if nome not in ('coretemp', 'nvme', 'k10temp'):
            continue
        for sensor in pasta.glob('temp*_input'):
            valor = ler(sensor)
            if valor is None or not -40000 <= valor <= 150000:
                continue
            rotulo = ler(sensor.with_name(sensor.name.replace('_input', '_label')), str) or sensor.stem
            if nome == 'nvme':
                if sensor.name != 'temp1_input':
                    continue
                chave = 'SSD NVMe'
            elif rotulo.startswith('Core '):
                chave = 'Núcleo ' + rotulo.split()[-1]
            else:
                chave = 'CPU'
            resposta[chave] = max(resposta.get(chave, -40), round(valor / 1000, 1))
    return resposta


def tempos_cpu(proc):
    valores = list(map(int, (proc / 'stat').read_text().splitlines()[0].split()[1:9]))
    return sum(valores), valores[3] + valores[4]


def amostra(raiz=HOST):
    proc = raiz / 'proc'
    classe = raiz / 'sys/class'
    rede = raiz / 'rede'
    energia = classe / 'power_supply'
    total, inativo = tempos_cpu(proc)
    rx, tx = ler(rede / 'rx_bytes'), ler(rede / 'tx_bytes')
    inicio = time.monotonic()
    time.sleep(1)
    dt, di = tempos_cpu(proc)
    segundo = time.monotonic() - inicio
    memoria = {}
    for linha in (proc / 'meminfo').read_text().splitlines():
        chave, valor = linha.split(':', 1)
        if chave in {'MemTotal', 'MemAvailable', 'SwapTotal', 'SwapFree'}:
            memoria[chave] = int(valor.split()[0]) * 1024
    disco = shutil.disk_usage(raiz / 'dados')

    def taxa(nome, inicial):
        fim = ler(rede / nome)
        if inicial is not None and fim is not None and fim >= inicial:
            return round((fim - inicial) / segundo)
        return None

    return {
        'cpu': round(100 * (1 - (di - inativo) / (dt - total)), 1) if dt > total else None,
        'ram_total': memoria['MemTotal'], 'ram_livre': memoria['MemAvailable'],
        'swap_total': memoria['SwapTotal'], 'swap_livre': memoria['SwapFree'],
        'disco_total': disco.total, 'disco_livre': disco.free,
        'uptime': int(float((proc / 'uptime').read_text().split()[0])),
        'rx': taxa('rx_bytes', rx), 'tx': taxa('tx_bytes', tx),
        'temperaturas': sensores(classe),
        'bateria': ler(energia / 'BAT1/capacity'), 'energia': ler(energia / 'ACAD/online'),
    }


def enfileirar(metricas, pasta=FILA):
    evento = {'event_id': str(uuid.uuid4()), 'sent_at': datetime.now(UTC).isoformat(), 'metricas': metricas}
    caminho = pasta / f"{evento['event_id']}.json"
    provisorio = pasta / 'parcial.tmp'
    provisorio.write_text(json.dumps(evento, allow_nan=False))
    provisorio.replace(caminho)
    arquivos = sorted(pasta.glob('*.json'), key=lambda p: p.stat().st_mtime)
    for antigo in arquivos[:-MAX_FILA]:
        antigo.unlink(missing_ok=True)


def main():
    anteriores = {}
    while True:
        inicio = time.monotonic()
        try:
            dados = amostra()
            try:
                dados['containers'], anteriores = inventario(anteriores)
            except (OSError, KeyError, ValueError, IndexError, http.client.HTTPException):
                dados['containers'] = None
                logger.warning('docker.indisponivel')
            enfileirar(dados)
        except Exception as erro:
            logger.error('amostra.falhou tipo=%s', type(erro).__name__)
        time.sleep(max(1, PERIODO - (time.monotonic() - inicio)))


if __name__ == '__main__':
    main()
