import json
from datetime import timedelta
from uuid import uuid4

import pytest
from django.urls import reverse
from django.utils import timezone

from agent import coletor
from .indicadores import historico
from .models import Agente, Amostra
from .telemetria import importar
from .tests import gestor, leitor, servidor, token

pytestmark = pytest.mark.django_db


def evento(agora=None):
    dados = {
        'cpu': 14.8, 'ram_total': 8000000000, 'ram_livre': 5000000000,
        'swap_total': 0, 'swap_livre': 0, 'disco_total': 1000000, 'disco_livre': 850000,
        'uptime': 200000, 'rx': 0, 'tx': None, 'bateria': 95, 'energia': 1,
        'temperaturas': {'CPU': 55, 'Núcleo 0': 52, 'SSD NVMe': 58.9},
        'containers': [{'nome': 'exemplo', 'imagem': 'postgres:16-alpine', 'estado': 'running',
                        'saude': 'healthy', 'cpu': 0, 'ram': 5 * 1024**2}],
    }
    return {'event_id': str(uuid4()), 'sent_at': (agora or timezone.now()).isoformat(), 'metricas': dados}


def codificar(registro):
    return json.dumps(registro).encode()


def test_coleta_e_telas_com_acesso_por_servidor(servidor, token, gestor, leitor, client):
    dados = codificar(evento())
    assert importar(dados, token)
    assert not importar(dados, token)
    assert servidor.agentes.get().ultimo_sinal
    assert Amostra.objects.count() == 1
    detalhe = reverse('infra:detalhe', args=[servidor.pk])
    client.force_login(leitor)
    assert client.get(detalhe, HTTP_HX_REQUEST='true').status_code == 404
    servidor.leitores.add(leitor)
    for usuario in (leitor, gestor):
        client.force_login(usuario)
        html = client.get(reverse('infra:painel')).content.decode()
        assert 'Hardware e containers' in html and '37,5%' in html
        html = client.get(detalhe).content.decode()
        assert 'postgres:16-alpine' in html and 'SSD NVMe' in html and '1 de 1 em execução' in html
        parcial = client.get(detalhe, {'horas': 24}, HTTP_HX_REQUEST='true')
        assert parcial['X-Infra-Painel'] == '1'
        assert parcial.context['serie']['tabela'][0][2] == 37.5
        assert 'Período inválido' in client.get(detalhe, {'horas': 3000}).content.decode()
    Agente.objects.update(revogado_em=timezone.now())
    assert 'postgres:16-alpine' not in client.get(detalhe).content.decode()
    with pytest.raises(Agente.DoesNotExist):
        importar(codificar(evento()), token)


def test_historico_lacunas_ordem_e_retencao(servidor, token):
    agora = timezone.now()
    Agente.objects.update(emitido_em=agora - timedelta(days=10))
    agente = servidor.agentes.get()
    Amostra.objects.create(agente=agente, evento=uuid4(), coletada_em=agora - timedelta(days=8), dados={})
    for minutos in (1, 10, 2):
        assert importar(codificar(evento(agora - timedelta(minutes=minutos))), token)
    assert agente.amostras.count() == 3
    agente.refresh_from_db()
    assert agente.ultimo_sinal == agora - timedelta(minutes=1)
    serie = historico(agente, agora, '1')
    assert all(linha.count('M') == 2 for linha in serie['linhas'])


@pytest.mark.parametrize('campo,valor', [
    ('cpu', float('nan')), ('ram_livre', 10**11), ('temperaturas', {'desconhecido': 9}),
    ('bateria', True), ('containers', [{'nome': 'x'}]), ('extra', 'indevido'),
])
def test_rejeita_metricas_invalidas(campo, valor, token):
    registro = evento()
    registro['metricas'][campo] = valor
    with pytest.raises(ValueError):
        importar(codificar(registro), token)
    assert not Amostra.objects.exists()


def test_coleta_sem_docker_ou_sensores(servidor, token, gestor, client):
    agora = timezone.now()
    Agente.objects.update(emitido_em=agora - timedelta(days=1))
    dados = evento(agora - timedelta(minutes=10))
    dados['metricas'].update(containers=None, temperaturas={}, bateria=None, energia=None)
    assert importar(codificar(dados), token)
    client.force_login(gestor)
    html = client.get(reverse('infra:detalhe', args=[servidor.pk])).content.decode()
    assert 'Leitura desatualizada' in html and 'Não foi possível consultar o Docker' in html


def test_fila_limitada_e_host(tmp_path, monkeypatch):
    proc = tmp_path / 'proc'
    proc.mkdir()
    (tmp_path / 'dados').mkdir()
    (proc / 'meminfo').write_text('MemTotal: 100 kB\nMemAvailable: 80 kB\nSwapTotal: 20 kB\nSwapFree: 15 kB\n')
    (proc / 'uptime').write_text('100.5 50')
    (proc / 'stat').write_text('cpu 10 0 0 90 0 0 0 0')
    monkeypatch.setattr(coletor.time, 'sleep', lambda _: (proc / 'stat').write_text('cpu 40 0 0 160 0 0 0 0'))
    amostra = coletor.amostra(tmp_path)
    assert amostra['cpu'] == 30 and amostra['ram_livre'] == 80 * 1024
    assert amostra['temperaturas'] == {} and amostra['tx'] is None
    monkeypatch.setattr(coletor, 'MAX_FILA', 3)
    for _ in range(5):
        coletor.enfileirar(amostra, tmp_path)
    assert len(list(tmp_path.glob('*.json'))) == 3


def test_docker_so_leitura_e_deltas():
    with pytest.raises(ValueError):
        coletor.leitura_docker('other')
    dados = {'cpu_stats': {'system_cpu_usage': 3000, 'online_cpus': 4, 'cpu_usage': {'total_usage': 150}},
             'memory_stats': {'usage': 3200, 'stats': {'inactive_file': 200}}}
    assert coletor.uso_container(dados, None) == (None, 3000, (3000, 150))
    assert coletor.uso_container(dados, (1000, 50))[0] == 20
