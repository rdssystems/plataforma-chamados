"""Classificação compartilhada pelo painel e pelo processo de alertas."""
from dataclasses import dataclass

ROTULOS = {'normal': 'Normal', 'atencao': 'Atenção', 'alto': 'Alto',
           'critico': 'Crítico', 'indefinido': 'Sem dados'}
ORDEM = {'indefinido': -1, 'normal': 0, 'atencao': 1, 'alto': 2, 'critico': 3}


@dataclass(frozen=True)
class Condicao:
    nome: str
    nivel: str
    detalhe: str
    espera: int | None = None  # segundos de persistência, None = indicador visual

    @property
    def rotulo(self):
        return ROTULOS[self.nivel]


def percentual(total, livre):
    return round(100 * (total - livre) / total, 1) if total else None


def faixa(nome, valor, limites, unidade, espera=None):
    if valor is None:
        return Condicao(nome, 'indefinido', 'Sem leitura', espera)
    nivel = 'normal'
    for limite, cor in limites:
        if valor >= limite:
            nivel = cor
    detalhe = f'{valor:g}{unidade}'.replace('.', ',')
    return Condicao(nome, nivel, detalhe, espera)


def classificar(d):
    uso = [(80, 'atencao'), (90, 'alto'), (98, 'critico')]
    disco = [(70, 'atencao'), (85, 'alto'), (95, 'critico')]
    itens = {'cpu': faixa('Processador', d['cpu'], uso, '%', 300)}
    for campo, nome in [('ram', 'Memória RAM'), ('swap', 'Swap'), ('disco', 'Armazenamento')]:
        valor = percentual(d[campo + '_total'], d[campo + '_livre'])
        itens[campo] = faixa(nome, valor, disco if campo == 'disco' else uso, '%',
                             {'disco': 0, 'ram': 300}.get(campo))
    for nome, valor in d['temperaturas'].items():
        limites = [(65, 'atencao'), (75, 'critico')] if nome == 'SSD NVMe' else [(75, 'atencao'), (85, 'critico')]
        itens['temp_' + nome] = faixa(nome, valor, limites, ' °C', None if nome.startswith('Núcleo') else 0)
    itens['energia'] = {
        0: Condicao('Alimentação', 'alto', 'Energia externa desconectada', 0),
        1: Condicao('Alimentação', 'normal', 'Na tomada', 0),
        None: Condicao('Alimentação', 'indefinido', 'Sem leitura', 0),
    }[d['energia']]
    bateria = d['bateria']
    itens['bateria'] = faixa('Bateria', bateria, [], '%', 0)
    if bateria is not None and bateria <= 30 and d['energia'] != 1:
        itens['bateria'] = Condicao('Bateria', 'critico' if bateria <= 15 else 'atencao', f'{bateria}%', 0)
    for chave, nome in [('rx', 'Recebido'), ('tx', 'Enviado')]:
        itens[chave] = Condicao(nome, 'normal' if d[chave] is not None else 'indefinido', 'Contador de rede')
    itens['docker'] = (Condicao('Inventário Docker', 'critico', 'Consulta indisponível', 120)
                       if d['containers'] is None else Condicao('Inventário Docker', 'normal', 'Consulta disponível', 120))
    for c in d['containers'] or []:
        nome = c['nome']
        estado = c['estado']
        if estado != 'running':
            nivel, texto = 'critico', f'Fora de execução ({estado})'
        elif c['saude'] == 'unhealthy':
            nivel, texto = 'critico', 'Falha na verificação de saúde'
        elif c['saude'] == 'health: starting':
            nivel, texto = 'atencao', 'Iniciando'
        else:
            nivel, texto = 'normal', 'Em execução'
        itens['docker/' + nome] = Condicao(nome, nivel, texto, 120)
    return itens
