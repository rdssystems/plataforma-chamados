import hashlib
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.db.models import Max, Q
from simple_history.models import HistoricalRecords


JANELA_SINAL = timedelta(minutes=3)


def hash_token(token):
    return hashlib.sha256(token.encode('ascii')).hexdigest()


class Servidores(models.QuerySet):
    def visiveis(self, usuario):
        if not usuario.is_authenticated or not usuario.is_active:
            return self.none()
        if usuario.is_superuser:
            return self
        return self.filter(leitores=usuario)

    def com_sinal(self):
        return self.annotate(
            ultimo_sinal=Max('agentes__ultimo_sinal', filter=Q(agentes__revogado_em__isnull=True))
        )


class Servidor(models.Model):
    class Ambiente(models.TextChoices):
        PRODUCAO = 'producao', 'Produção'
        HOMOLOGACAO = 'homologacao', 'Homologação'
        DESENVOLVIMENTO = 'desenvolvimento', 'Desenvolvimento'

    class Tipo(models.TextChoices):
        FISICO = 'fisico', 'Físico'
        VIRTUAL = 'virtual', 'Virtual'
        OUTRO = 'outro', 'Outro'

    nome = models.CharField('Nome do servidor', max_length=100, unique=True)
    host = models.CharField('Hostname ou IP', max_length=253)
    ambiente = models.CharField('Ambiente', max_length=20, choices=Ambiente.choices)
    tipo = models.CharField('Tipo', max_length=12, choices=Tipo.choices, blank=True)
    sistema = models.CharField('Sistema operacional', max_length=100, blank=True)
    localizacao = models.CharField('Localização', max_length=120, blank=True)
    descricao = models.TextField('Descrição', max_length=1000, blank=True)
    plataformas = models.ManyToManyField(
        'plataformas.Plataforma', related_name='servidores', blank=True, verbose_name='Plataformas',
    )
    leitores = models.ManyToManyField(
        settings.AUTH_USER_MODEL, related_name='servidores_visiveis', blank=True, verbose_name='Leitores',
    )
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)
    objects = Servidores.as_manager()
    history = HistoricalRecords(m2m_fields=['plataformas', 'leitores'])

    class Meta:
        ordering = ['nome']
        verbose_name_plural = 'Servidores'

    def __str__(self):
        return self.nome

    def situacao(self, agora):
        """Usar com com_sinal(). Considera apenas a credencial vigente."""
        if self.ultimo_sinal is None:
            return 'desconhecido'
        if self.ultimo_sinal < agora - JANELA_SINAL:
            return 'desatualizado'
        return 'recente'


class Agente(models.Model):
    servidor = models.ForeignKey(Servidor, on_delete=models.PROTECT, related_name='agentes')
    token_hash = models.CharField(max_length=64, unique=True, editable=False)
    emitido_em = models.DateTimeField(auto_now_add=True)
    revogado_em = models.DateTimeField(null=True, blank=True)
    revogado_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)
    ultimo_sinal = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['servidor'], condition=Q(revogado_em__isnull=True), name='infra_agente_ativo_unico',
            ),
        ]


class Sinal(models.Model):
    agente = models.ForeignKey(Agente, on_delete=models.CASCADE, related_name='sinais')
    evento = models.UUIDField()
    enviado_em = models.DateTimeField(db_index=True)
    recebido_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['agente', 'evento'], name='infra_sinal_unico'),
        ]


class Amostra(models.Model):
    agente = models.ForeignKey(Agente, on_delete=models.CASCADE, related_name='amostras')
    evento = models.UUIDField()
    coletada_em = models.DateTimeField(db_index=True)
    recebida_em = models.DateTimeField(auto_now_add=True)
    dados = models.JSONField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=['agente', 'evento'], name='infra_amostra_unica')]
        indexes = [models.Index(fields=['agente', '-coletada_em'], name='infra_amostra_tempo')]


class Incidente(models.Model):
    servidor = models.ForeignKey(Servidor, on_delete=models.CASCADE, related_name='incidentes')
    chave = models.CharField(max_length=220)
    recurso = models.CharField(max_length=220)
    nivel = models.CharField(max_length=12)
    detalhe = models.CharField(max_length=240)
    inicio = models.DateTimeField()
    fim = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-inicio', '-pk']
        constraints = [models.UniqueConstraint(
            fields=['servidor', 'chave'], condition=Q(fim__isnull=True), name='infra_incidente_aberto',
        )]


class EventoAlerta(models.Model):
    incidente = models.ForeignKey(Incidente, on_delete=models.CASCADE, related_name='eventos')
    criado_em = models.DateTimeField()
    nivel = models.CharField(max_length=12)
    detalhe = models.CharField(max_length=240)
    tentativas = models.PositiveSmallIntegerField(default=0)
    enviar_em = models.DateTimeField(null=True, blank=True, db_index=True)
    enviado_em = models.DateTimeField(null=True, blank=True)
    erro = models.CharField(max_length=40, blank=True)

    class Meta:
        ordering = ['-pk']
