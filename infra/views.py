from collections import Counter

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .forms import ServidorForm
from .indicadores import PERIODOS, historico, resumo
from .models import Agente, Incidente, Servidor


# Valor do filtro, título, ícone e explicação do recorte.
INDICADORES = [
    ('', 'Servidores', 'hdd-stack', 'Todos os cadastros'),
    ('recente', 'Sinal recente', 'activity', 'Nos últimos 3 minutos'),
    ('desatualizado', 'Desatualizado', 'clock-history', 'Há mais de 3 minutos'),
    ('desconhecido', 'Desconhecido', 'question-circle', 'Sem sinal do agente atual'),
]


@login_required
@require_GET
@never_cache
def painel(request):
    agora = timezone.now()
    servidores = list(Servidor.objects.visiveis(request.user).com_sinal().order_by('nome'))
    if not servidores and not request.user.is_superuser:
        raise PermissionDenied
    filtro = request.GET.get('situacao', '')
    valido = filtro in {item[0] for item in INDICADORES}
    contexto = {'agora': agora, 'filtro': filtro, 'valido': valido}
    if valido:
        # Uma leitura e um único instante de corte para os cartões e a lista da equipe.
        for servidor in servidores:
            servidor.estado = servidor.situacao(agora)
        totais = Counter(s.estado for s in servidores)
        totais[''] = len(servidores)
        selecionados = [s for s in servidores if not filtro or s.estado == filtro]
        pagina = Paginator(selecionados, 15).get_page(request.GET.get('page'))
        if len(selecionados) == 1:
            alvo = selecionados[0]
            contexto['alvo'] = alvo
            contexto['leitura'] = resumo(alvo.agentes.filter(revogado_em=None).first(), agora)
        contexto.update(
            total=len(servidores),
            indicadores=[(*item, totais[item[0]]) for item in INDICADORES],
            pagina=pagina,
        )
    if request.headers.get('HX-Request') == 'true':
        resposta = render(request, 'infra/leituras.html', contexto)
        resposta['X-Infra-Painel'] = '1'
        return resposta
    return render(request, 'infra/painel.html', contexto)


@login_required
@require_GET
@never_cache
def detalhe(request, pk):
    servidor = get_object_or_404(Servidor.objects.visiveis(request.user), pk=pk)
    agente = servidor.agentes.filter(revogado_em=None).first()
    agora = timezone.now()
    servidor.ultimo_sinal = agente.ultimo_sinal if agente else None
    servidor.estado = servidor.situacao(agora)
    periodo = request.GET.get('horas', '1')
    leitura = resumo(agente, agora)
    contexto = {'servidor': servidor, 'agente': agente, 'agora': agora, 'leitura': leitura,
                'abertos': servidor.incidentes.filter(fim=None)}
    if leitura and periodo in PERIODOS:
        contexto['serie'] = historico(agente, agora, periodo)
    if request.headers.get('HX-Request') == 'true':
        resposta = render(request, 'infra/metricas.html', contexto)
        resposta['X-Infra-Painel'] = '1'
        return resposta
    return render(request, 'infra/detalhe.html', contexto)


@login_required
@require_GET
@never_cache
def alertas(request):
    servidores = Servidor.objects.visiveis(request.user)
    if not request.user.is_superuser and not servidores.exists():
        raise PermissionDenied
    alvo = request.GET.get('servidor')
    servidor = get_object_or_404(servidores, pk=alvo) if alvo and alvo.isdecimal() and len(alvo) < 19 else None
    if alvo and not servidor:
        raise PermissionDenied
    todos = Incidente.objects.filter(servidor__in=servidores).select_related('servidor')
    if servidor:
        todos = todos.filter(servidor=servidor)
    filtro = request.GET.get('estado', 'todos')
    ativos = todos.filter(fim=None)
    exibidos = {'abertos': ativos, 'resolvidos': todos.exclude(fim=None)}.get(filtro, todos)
    pagina = Paginator(exibidos.prefetch_related('eventos'), 15).get_page(request.GET.get('page'))
    return render(request, 'infra/alertas.html', {'pagina': pagina, 'servidor': servidor, 'servidores': servidores,
                  'filtro': filtro, 'ativos': ativos.count(), 'total': todos.count()})


@login_required
@require_http_methods(['GET', 'POST'])
@never_cache
def cadastro(request, pk=None):
    if not request.user.is_superuser:
        raise PermissionDenied
    servidor = get_object_or_404(Servidor, pk=pk) if pk is not None else None
    form = ServidorForm(request.POST if request.method == 'POST' else None, instance=servidor)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            servidor = form.save()
        messages.success(request, 'Servidor atualizado.' if pk else 'Servidor cadastrado.')
        return redirect('infra:detalhe', pk=servidor.pk)
    return render(request, 'infra/cadastro.html', {'form': form, 'servidor': servidor})


@login_required
@require_POST
@transaction.atomic
def revogar(request, pk, agente_id):
    if not request.user.is_superuser:
        raise PermissionDenied
    agente = get_object_or_404(
        Agente.objects.select_for_update(), pk=agente_id, servidor_id=pk, revogado_em=None,
    )
    agente.revogado_em = timezone.now()
    agente.revogado_por = request.user
    agente.save(update_fields=['revogado_em', 'revogado_por'])
    messages.success(request, 'Credencial revogada. O agente precisa de outra credencial para enviar sinais.')
    return redirect('infra:detalhe', pk=pk)
