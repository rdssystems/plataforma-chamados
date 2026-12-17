from datetime import timedelta

from .condicoes import Condicao, classificar, percentual
from .models import JANELA_SINAL

ESTADOS = {'running': 'Em execução', 'paused': 'Pausado', 'restarting': 'Reiniciando',
           'exited': 'Parado', 'created': 'Criado', 'dead': 'Inativo', 'removing': 'Em remoção'}
SAUDE = {'healthy': 'Saudável', 'unhealthy': 'Falha', 'health: starting': 'Iniciando'}
PERIODOS = {'1': '1 hora', '6': '6 horas', '24': '24 horas'}


def resumo(agente, agora):
    ultima = agente.amostras.order_by('-coletada_em').first() if agente else None
    if not ultima:
        return None
    dados = ultima.dados
    antiga = ultima.coletada_em < agora - JANELA_SINAL
    condicoes = classificar(dados)
    if antiga:
        condicoes = {k: Condicao(v.nome, 'indefinido', 'Leitura antiga') for k, v in condicoes.items()}
    sensores = [(nome, valor, condicoes['temp_' + nome]) for nome, valor in dados['temperaturas'].items()]
    recursos = []
    for nome, rotulo in [('ram', 'Memória RAM'), ('disco', 'Armazenamento'), ('swap', 'Swap')]:
        total = dados[nome + '_total']
        livre = dados[nome + '_livre']
        recursos.append({'nome': rotulo, 'percentual': percentual(total, livre), 'total': total,
                         'usado': total - livre, 'livre': livre, 'condicao': condicoes[nome]})
    containers = dados['containers']
    for item in containers or []:
        item['condicao'] = condicoes['docker/' + item['nome']]
        item['saude_nivel'] = 'indefinido' if antiga else {
            'healthy': 'normal', 'unhealthy': 'critico', 'health: starting': 'atencao',
        }.get(item['saude'], 'indefinido')
        item['situacao'] = ESTADOS.get(item['estado'], item['estado'])
        item['verificacao'] = SAUDE.get(item['saude'], 'Sem verificação')
    return {'quando': ultima.coletada_em, 'antiga': antiga, 'condicoes': condicoes, 'sensores': sensores,
            'verificados': sum(c['saude'] == 'healthy' and c['estado'] == 'running' for c in containers or []),
            'recursos': recursos, 'dados': dados, 'dias': dados['uptime'] // 86400,
            'horas': (dados['uptime'] % 86400) // 3600, 'minutos': (dados['uptime'] % 3600) // 60,
            'rodando': sum(c['estado'] == 'running' for c in containers or [])}


def historico(agente, agora, periodo):
    duracao = timedelta(hours=int(periodo))
    inicio = agora - duracao
    amostras = agente.amostras.filter(coletada_em__range=(inicio, agora)).order_by('coletada_em').values_list(
        'coletada_em', 'dados__cpu', 'dados__ram_total', 'dados__ram_livre',
    )
    # Coordenadas em unidades do viewBox. Uma interrupção separa os segmentos.
    series = [[], []]
    anteriores = [None, None]
    tabela = []
    for instante, cpu, total, livre in amostras:
        ram = percentual(total, livre)
        tabela.append((instante, cpu, ram))
        x = (instante - inicio) / duracao * 1000
        for indice, valor in enumerate((cpu, ram)):
            if valor is None:
                anteriores[indice] = None
                continue
            if anteriores[indice] is None or instante - anteriores[indice] > JANELA_SINAL:
                series[indice].append([])
            series[indice][-1].append(f'{x:.2f},{(100 - valor) * 2:.2f}')
            anteriores[indice] = instante
    linhas = []
    for grupos in series:
        # O traço com pontas redondas também mostra uma medição isolada.
        linhas.append(' '.join('M' + ' L'.join(g if len(g) > 1 else g * 2) for g in grupos))
    return {'inicio': inicio, 'fim': agora, 'linhas': linhas, 'tabela': tabela[::-1],
            'periodo': periodo, 'periodos': PERIODOS}
