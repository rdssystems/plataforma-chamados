"""Avaliação periódica das últimas amostras, independente do coletor e da interface."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from notificacoes.models import Notificacao
from .condicoes import Condicao, ORDEM, ROTULOS, classificar
from .models import Agente, EventoAlerta, Incidente, JANELA_SINAL, Servidor


def registrar(incidente, condicao, agora):
    servidor = incidente.servidor
    evento = EventoAlerta.objects.create(incidente=incidente, nivel=condicao.nivel,
                                         detalhe=condicao.detalhe, criado_em=agora, enviar_em=agora)
    titulo = 'Recuperado' if incidente.fim else ROTULOS[evento.nivel]
    mensagem = f'{servidor.nome} · {titulo} · {incidente.recurso} — {evento.detalhe}'
    usuarios = get_user_model().objects.filter(is_active=True).filter(
        Q(is_superuser=True) | Q(pk__in=servidor.leitores.values('pk')))
    for usuario in usuarios:
        Notificacao.objects.create(destinatario=usuario, alerta=evento, mensagem=mensagem)


def persistiu(serie, chave, nivel, segundos):
    if not segundos:
        return True
    anterior = inicio = serie[0][0]
    for instante, itens in serie:
        if anterior - instante > timedelta(seconds=95) or chave not in itens:
            return False
        if ORDEM[itens[chave].nivel] < ORDEM[nivel]:
            return False
        # Tolerância de dois segundos para variação do tempo de leitura dos sensores.
        if (inicio - instante).total_seconds() >= segundos - 2:
            return True
        anterior = instante
    return False


def verificar(agente, agora, abertos):
    ultimas = list(agente.amostras.filter(coletada_em__lte=agora).order_by('-coletada_em')[:9])
    ultima = ultimas[0].coletada_em if ultimas else agente.ultimo_sinal or agente.emitido_em
    if agora - ultima > JANELA_SINAL:
        return [(agora, {'sinal': Condicao('Coleta', 'critico', 'Sem atualização há mais de 3 minutos', 0)})]
    serie = [(a.coletada_em, classificar(a.dados)) for a in ultimas]
    if not serie:
        serie = [(ultima, {})]
    if ultimas or agente.ultimo_sinal:
        serie[0][1]['sinal'] = Condicao('Coleta', 'normal', 'Comunicação restabelecida', 0)
    # Uma consulta indisponível não significa que todos os containers pararam.
    conhecidos = {k for k in abertos if k.startswith('docker/')}
    for _, itens in reversed(serie):
        if 'docker' not in itens or itens['docker'].nivel != 'normal':
            continue
        for chave in conhecidos - itens.keys():
            itens[chave] = Condicao(chave[7:], 'critico', 'Ausente do inventário Docker', 120)
        conhecidos.update(k for k in itens if k.startswith('docker/'))
    return serie


@transaction.atomic
def avaliar(servidor_id, agora=None):
    agora = agora or timezone.now()
    servidor = Servidor.objects.select_for_update().get(pk=servidor_id)
    agente = Agente.objects.filter(servidor=servidor, revogado_em=None).first()
    if not agente:
        return
    abertos = {i.chave: i for i in servidor.incidentes.filter(fim=None)}
    serie = verificar(agente, agora, abertos)
    for chave, cond in serie[0][1].items():
        if cond.espera is None or cond.nivel == 'indefinido':
            continue
        atual = abertos.get(chave)
        if cond.nivel == 'normal':
            if atual:
                # Aguardar uma segunda leitura normal para evitar oscilações.
                if chave != 'sinal':
                    if len(serie) < 2 or serie[0][0] - serie[1][0] > timedelta(seconds=95):
                        continue
                    antes = serie[1][1].get(chave)
                    if not antes or antes.nivel != 'normal':
                        continue
                atual.fim = agora
                atual.save(update_fields=['fim'])
                registrar(atual, cond, agora)
            continue
        if cond.nivel == 'atencao' and chave != 'disco':
            continue
        if atual and ORDEM[cond.nivel] <= ORDEM[atual.nivel]:
            continue
        minimo = 'alto' if chave in ('cpu', 'ram') and not atual else cond.nivel
        if not persistiu(serie, chave, minimo, cond.espera):
            continue
        if not atual:
            # Após uma recuperação, só a elevação da gravidade ignora o intervalo de silêncio.
            recente = servidor.incidentes.filter(chave=chave, fim__gt=agora - timedelta(minutes=5)).first()
            if recente and ORDEM[recente.nivel] >= ORDEM[cond.nivel]:
                continue
            atual = Incidente(servidor=servidor, chave=chave, recurso=cond.nome, inicio=agora)
        atual.nivel = cond.nivel
        atual.detalhe = cond.detalhe
        atual.save()
        registrar(atual, cond, agora)
