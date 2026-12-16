from datetime import timedelta
from io import StringIO
from uuid import uuid4

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command, CommandError
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from plataformas.models import Plataforma
from .models import Agente, Servidor, Sinal, hash_token

pytestmark = pytest.mark.django_db
Usuario = get_user_model()


@pytest.fixture(autouse=True)
def limpar_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def gestor():
    return Usuario.objects.create_superuser(username='gestor')


@pytest.fixture
def leitor():
    return Usuario.objects.create_user(username='leitor', deve_trocar_senha=False)


@pytest.fixture
def servidor():
    return Servidor.objects.create(nome='Servidor de teste', host='teste.local', ambiente='homologacao')


@pytest.fixture
def token(servidor, tmp_path):
    arquivo = tmp_path / 'credencial'
    saida = StringIO()
    call_command('emitir_token_infra', servidor.pk, str(arquivo), stdout=saida)
    valor = arquivo.read_text()
    assert len(valor) == 43 and valor not in saida.getvalue()
    assert servidor.agentes.get().token_hash == hash_token(valor)
    return valor


def sinal(instante=None):
    return {'event_id': str(uuid4()), 'sent_at': (instante or timezone.now()).isoformat()}


def enviar(client, token, dados=None, *, secure=True):
    return client.post(reverse('infra_heartbeat'), data=sinal() if dados is None else dados,
                       content_type='application/json', secure=secure, HTTP_AUTHORIZATION=f'Bearer {token}')


def test_cadastro_e_acesso_por_servidor(client, gestor, leitor):
    url = reverse('infra:painel')
    assert client.get(url).status_code == 302
    client.force_login(gestor)
    html = client.get(url).content.decode()
    assert 'Como conectar o primeiro servidor' in html and 'Cadastrar servidor' in html
    assert client.get(reverse('infra:novo')).status_code == 200
    plataforma = Plataforma.objects.create(nome='Aplicativo')
    dados = {'nome': 'Principal', 'host': 'Servidor-interno', 'ambiente': 'producao',
             'leitores': [leitor.pk], 'plataformas': [plataforma.pk]}
    resposta = client.post(reverse('infra:novo'), dados)
    servidor = Servidor.objects.get()
    assert servidor.host == 'servidor-interno'
    assert servidor.history.first().history_user == gestor
    detalhe = reverse('infra:detalhe', args=[servidor.pk])
    assert resposta.url == detalhe
    html = client.get(detalhe).content.decode()
    assert 'emitir_token_infra' in html
    assert f'/chamados/?plataforma={plataforma.pk}' in html
    privado = Servidor.objects.create(nome='Privado', host='interno', ambiente='producao')
    client.force_login(leitor)
    assert 'InfraMonitor' in client.get(reverse('dashboard:index')).content.decode()
    resumo = client.get(url, HTTP_HX_REQUEST='true')
    assert resumo['X-Infra-Painel'] == '1'
    assert resumo.context['total'] == 1 and 'Privado' not in resumo.content.decode()
    assert 'Cadastrar servidor' not in client.get(url).content.decode()
    html = client.get(detalhe).content.decode()
    assert 'Aplicativo' in html and 'emitir_token_infra' not in html
    assert client.get(reverse('infra:detalhe', args=[privado.pk])).status_code == 404
    editar = reverse('infra:editar', args=[servidor.pk])
    assert client.post(editar, dados).status_code == 403
    assert client.post(reverse('infra:novo'), dados).status_code == 403
    client.force_login(gestor)
    assert 'checked' in client.get(editar).content.decode()
    assert client.post(editar, {**dados, 'leitores': [], 'nome': 'Novo nome'}).status_code == 302
    client.force_login(leitor)
    assert client.get(url).status_code == 403
    assert 'InfraMonitor' not in client.get(reverse('dashboard:index')).content.decode()


def test_administrador_de_chamados_sem_acesso(client, servidor):
    client.force_login(Usuario.objects.create_user(username='admin', papel='admin', deve_trocar_senha=False))
    assert client.get(reverse('infra:painel')).status_code == 403
    assert client.get(reverse('infra:detalhe', args=[servidor.pk])).status_code == 404
    assert client.get(reverse('infra:novo')).status_code == 403


@pytest.mark.parametrize('host', ['https://exemplo.org', '999.0.0.1', 'teste:123', 'usuario@host', 'a..com'])
def test_cadastro_invalido(client, gestor, host):
    client.force_login(gestor)
    resposta = client.post(reverse('infra:novo'), {'nome': 'Teste', 'host': host, 'ambiente': 'producao'})
    assert 'host' in resposta.context['form'].errors
    assert 'id_host-erro' in resposta.content.decode()
    assert not Servidor.objects.exists()


def test_token_em_arquivo_privado_sem_sobrescrever(servidor, tmp_path, settings):
    arquivo = tmp_path / 'existente'
    arquivo.write_text('preservado')
    with pytest.raises(CommandError):
        call_command('emitir_token_infra', servidor.pk, str(arquivo))
    assert arquivo.read_text() == 'preservado'
    with pytest.raises(CommandError):
        call_command('emitir_token_infra', servidor.pk, str(settings.BASE_DIR / 'recusado'))
    assert not Agente.objects.exists()


def test_sinal_ordenacao_e_reenvio(client, token, servidor):
    dados = sinal()
    assert enviar(client, token, dados).json() == {'ok': True, 'novo': True}
    assert enviar(client, token, dados).json()['novo'] is False
    assert enviar(client, token, sinal(timezone.now() - timedelta(minutes=5))).status_code == 200
    conflito = sinal(timezone.now() - timedelta(minutes=1))
    assert enviar(client, token, {**conflito, 'event_id': dados['event_id']}).status_code == 409
    assert Sinal.objects.count() == 2
    assert servidor.agentes.get().ultimo_sinal.isoformat() == dados['sent_at']


def test_revogacao_e_isolamento(client, gestor, leitor, servidor, token, tmp_path):
    assert enviar(client, token).status_code == 200
    agente = servidor.agentes.get()
    url = reverse('infra:revogar', args=[servidor.pk, agente.pk])
    servidor.leitores.add(leitor)
    client.force_login(leitor)
    assert client.post(url).status_code == 403
    client.force_login(gestor)
    html = client.get(reverse('infra:detalhe', args=[servidor.pk])).content.decode()
    assert token not in html and hash_token(token) not in html
    assert client.get(url).status_code == 405
    csrf = Client(enforce_csrf_checks=True)
    csrf.force_login(gestor)
    assert csrf.post(url).status_code == 403
    outra = tmp_path / 'segunda'
    with pytest.raises(CommandError):
        call_command('emitir_token_infra', servidor.pk, str(outra))
    assert not outra.exists()
    assert client.post(reverse('infra:revogar', args=[servidor.pk + 1, agente.pk])).status_code == 404
    assert client.post(url).status_code == 302
    assert enviar(client, token).status_code == 401
    agente.refresh_from_db()
    assert agente.revogado_por == gestor and agente.revogado_em
    call_command('emitir_token_infra', servidor.pk, str(outra))
    assert Servidor.objects.com_sinal().get().ultimo_sinal is None
    assert client.post(url).status_code == 404
    assert enviar(csrf, outra.read_text()).status_code == 200


def test_autenticacao_e_protocolo(client, gestor, token, settings):
    settings.DEBUG = False
    client.force_login(gestor)
    assert client.get(reverse('infra_heartbeat'), secure=True).status_code == 405
    assert client.post(reverse('infra_heartbeat'), secure=True).status_code == 401
    assert enviar(client, 'A' * 43).status_code == 401
    assert enviar(client, token, secure=False).status_code == 403
    assert enviar(client, token, ' ' * 2049).status_code == 413
    assert client.post(reverse('infra_heartbeat'), secure=True, HTTP_AUTHORIZATION=f'Bearer {token}').status_code == 415
    assert not Sinal.objects.exists()


def test_validacao_de_eventos(client, token, servidor):
    for dados in [
        {}, 'null', '[1]', '{', {**sinal(), 'event_id': 12}, {**sinal(), 'event_id': 'erro'},
        {**sinal(), 'servidor_id': servidor.pk + 1}, {**sinal(), 'sent_at': '2026-01-01T00:00:00'},
        sinal(timezone.now() + timedelta(minutes=2)), sinal(timezone.now() - timedelta(days=2)),
        '[' * 1001 + ']' * 1001,
    ]:
        assert enviar(client, token, dados).status_code == 400
    assert not Sinal.objects.exists()


def test_limite_por_agente(client, token):
    dados = sinal()
    for _ in range(20):
        assert enviar(client, token, dados).status_code == 200
    assert enviar(client, token).status_code == 429
    assert Sinal.objects.count() == 1


def test_filtros_sinal_atrasado_e_recuperacao(client, gestor, servidor, token):
    client.force_login(gestor)
    url = reverse('infra:painel')

    def conferir(estado):
        resposta = client.get(url, {'situacao': estado})
        indicadores = {item[0]: item[-1] for item in resposta.context['indicadores']}
        assert indicadores[estado] == resposta.context['pagina'].paginator.count == 1
        assert resposta.context['pagina'][0].estado == estado

    conferir('desconhecido')
    enviar(client, token, sinal(timezone.now() - timedelta(minutes=4)))
    conferir('desatualizado')
    assert client.get(url, {'situacao': 'recente'}).context['pagina'].paginator.count == 0
    enviar(client, token)
    conferir('recente')
    invalido = client.get(url, {'situacao': 'incorreta'})
    assert 'indicadores' not in invalido.context
    assert 'Filtro de situação inválido' in invalido.content.decode()


def test_paginacao_preserva_situacao(client, gestor):
    Servidor.objects.bulk_create([
        Servidor(nome=f'Exemplo {n:02d}', host=f'host-{n}', ambiente='homologacao') for n in range(16)
    ])
    client.force_login(gestor)
    url = reverse('infra:painel')
    resposta = client.get(url, {'situacao': 'desconhecido'})
    assert 'situacao=desconhecido&amp;page=2' in resposta.content.decode()
    final = client.get(url, {'situacao': 'desconhecido', 'page': '2'})
    assert len(final.context['pagina']) == 1
    assert 'Exemplo 15' in final.content.decode()


def test_ignora_relogio_adiantado_e_expurga_sinais_antigos(client, servidor, token):
    agente = servidor.agentes.get()
    velho = timezone.now() - timedelta(days=2)
    Sinal.objects.create(agente=agente, evento=uuid4(), enviado_em=velho)
    assert enviar(client, token, sinal(timezone.now() + timedelta(seconds=15))).status_code == 200
    agente.refresh_from_db()
    assert agente.ultimo_sinal <= timezone.now()
    assert agente.sinais.count() == 1
    assert not agente.sinais.filter(enviado_em=velho).exists()


def test_http_apenas_em_desenvolvimento_local(client, token, settings):
    settings.DEBUG = True
    assert enviar(client, token, secure=False).status_code == 200
    remoto = Client(REMOTE_ADDR='192.0.2.1')
    assert enviar(remoto, token, secure=False).status_code == 403
