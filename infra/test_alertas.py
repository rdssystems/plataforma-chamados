from datetime import timedelta
from unittest.mock import Mock
from uuid import uuid4

import pytest
from django.urls import reverse
from django.utils import timezone

from agent import discord, vigia
from notificacoes.models import Notificacao
from . import entrega
from .alertas import avaliar
from .condicoes import classificar
from .models import Amostra, EventoAlerta, Incidente
from .tests import gestor, leitor, servidor, token
from .test_telemetria import evento

pytestmark = pytest.mark.django_db


@pytest.fixture
def coletar(servidor, token):
    agente = servidor.agentes.get()
    agora = timezone.now() - timedelta(minutes=15)
    agente.emitido_em = agora
    agente.save()

    def adicionar(minuto, **valores):
        t = agora + timedelta(minutes=minuto)
        dados = evento()['metricas']
        dados.update(valores)
        Amostra.objects.create(agente=agente, coletada_em=t, evento=uuid4(), dados=dados)
        agente.ultimo_sinal = t
        agente.save()
        avaliar(servidor.pk, t)
        return t
    return adicionar


def test_limites_indicadores():
    d = evento()['metricas']
    d.update(temperaturas={'CPU': 85, 'SSD NVMe': 65}, bateria=10, energia=0)
    estados = classificar(d)
    assert estados['temp_CPU'].nivel == estados['bateria'].nivel == 'critico'
    assert estados['temp_SSD NVMe'].nivel == 'atencao'
    assert estados['tx'].nivel == estados['swap'].nivel == 'indefinido'
    assert estados['rx'].nivel == 'normal'
    for livre, nivel in [(310000, 'normal'), (300000, 'atencao'), (150000, 'alto'), (50000, 'critico')]:
        assert classificar(dict(d, disco_livre=livre))['disco'].nivel == nivel


def test_persistencia_escalada_recuperacao_e_silencio(coletar, servidor, gestor, leitor):
    servidor.leitores.add(leitor)
    for m in range(5):
        coletar(m, cpu=95)
    assert not Incidente.objects.exists()
    instante = coletar(5, cpu=95)
    avaliar(servidor.pk, instante)
    assert Incidente.objects.get().chave == 'cpu'
    assert Notificacao.objects.count() == 2
    coletar(6, cpu=None)
    coletar(7)
    assert not Incidente.objects.get().fim
    coletar(8)
    assert Incidente.objects.get().fim
    assert EventoAlerta.objects.count() == 2
    coletar(9, disco_livre=300000)
    coletar(10, disco_livre=20000)
    assert Incidente.objects.get(chave='disco').nivel == 'critico'
    coletar(11)
    coletar(12)
    coletar(13, disco_livre=20000)
    assert Incidente.objects.filter(chave='disco').count() == 1


def test_sinal_e_dados_antigos(coletar, servidor, gestor, client):
    t = coletar(0)
    avaliar(servidor.pk, t + timedelta(minutes=4))
    assert Incidente.objects.get().chave == 'sinal'
    client.force_login(gestor)
    html = client.get(reverse('infra:detalhe', args=[servidor.pk]), HTTP_HX_REQUEST='true').content.decode()
    assert 'infra-indefinido' in html and 'infra-normal' not in html
    coletar(5)
    assert Incidente.objects.get().fim


def test_container_ausente_e_docker_indisponivel(coletar):
    coletar(0)
    for m in (1, 2, 3):
        coletar(m, containers=[])
    assert Incidente.objects.get().chave == 'docker/exemplo'
    for m in (4, 5, 6):
        coletar(m, containers=None)
    assert Incidente.objects.filter(fim=None).count() == 2
    coletar(7)
    coletar(8)
    assert not Incidente.objects.filter(fim=None).exists()


def test_lacuna_nao_confirma_pico(coletar):
    for m in [0, 1, 4, 5, 6]:
        coletar(m, ram_livre=1000)
    assert not Incidente.objects.exists()


def test_acesso_sino_e_revogacao(coletar, servidor, gestor, leitor, client):
    servidor.leitores.add(leitor)
    coletar(15, energia=0)
    notif = Notificacao.objects.para(leitor).get()
    assert notif.destino == reverse('infra:detalhe', args=[servidor.pk])
    client.force_login(leitor)
    url = reverse('infra:alertas')
    sino = reverse('notificacoes:notificacao_list')
    assert 'Alimentação' in client.get(url).content.decode()
    assert notif.destino in client.get(sino).content.decode()
    assert 'infra-alto' in client.get(notif.destino, HTTP_HX_REQUEST='true').content.decode()
    servidor.leitores.clear()
    assert client.get(url).status_code == 403
    assert 'Alimentação' not in client.get(sino).content.decode()
    assert not Notificacao.objects.para(leitor).exists()
    assert client.post(reverse('notificacoes:marcar_lida', args=[notif.pk])).status_code == 404
    client.force_login(gestor)
    assert 'Alimentação' in client.get(url, {'estado': 'abertos'}).content.decode()


def test_entrega_discord_com_retentativa(coletar, monkeypatch):
    coletar(10, energia=0)
    enviar = Mock(side_effect=[(429, 90), (200, 0)])
    monkeypatch.setattr(entrega, 'publicar', enviar)
    entrega.entregar(None)
    entrega.entregar('teste')
    evento = EventoAlerta.objects.get()
    assert evento.erro == 'HTTP 429' and evento.enviar_em > timezone.now() + timedelta(seconds=80)
    entrega.entregar('teste')
    assert enviar.call_count == 1
    EventoAlerta.objects.update(enviar_em=timezone.now())
    entrega.entregar('teste')
    entrega.entregar('teste')
    assert enviar.call_count == 2
    assert EventoAlerta.objects.get().enviado_em


def test_discord_destino_fixo_erros_sem_segredos(tmp_path, monkeypatch, caplog):
    f = tmp_path / 'destino'
    f.write_text('https://externo.invalid/enganoso')
    assert discord.ler_destino(f) is None
    segredo = 'a' * 60
    f.write_text('https://discord.com/api/webhooks/' + '1' * 18 + '/' + segredo)
    destino = discord.ler_destino(f)
    assert destino.endswith(segredo)
    con = Mock()
    con.request.side_effect = OSError(segredo)
    monkeypatch.setattr(discord.http.client, 'HTTPSConnection', lambda host, timeout: con)
    assert discord.publicar(destino, 'Teste', 'Mensagem', 1, timezone.now()) == (0, 0)
    assert segredo not in caplog.text


def test_verificador_externo(monkeypatch):
    enviar = Mock(return_value=(200, 0))
    monkeypatch.setattr(vigia, 'publicar', enviar)
    falhas, anterior = 0, False
    for ok in [False, False, True, False, False, False, False, True, True]:
        falhas, anterior = vigia.ciclo(ok, falhas, anterior, 'teste')
    assert enviar.call_count == 2 and not anterior
