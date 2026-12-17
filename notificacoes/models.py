from django.db import models
from django.conf import settings
from django.urls import reverse


class Notificacoes(models.QuerySet):
    def para(self, usuario):
        from infra.models import Servidor
        return self.filter(destinatario=usuario).filter(
            models.Q(chamado__isnull=False) |
            models.Q(alerta__incidente__servidor__in=Servidor.objects.visiveis(usuario))
        )


class Notificacao(models.Model):
    objects = Notificacoes.as_manager()
    alerta = models.ForeignKey('infra.EventoAlerta', on_delete=models.CASCADE, null=True, blank=True)
    destinatario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notificacoes'
    )
    chamado = models.ForeignKey(
        'chamados.Chamado',
        null=True, blank=True,
        on_delete=models.CASCADE,
        related_name='notificacoes'
    )
    mensagem = models.CharField(max_length=640)
    lida = models.BooleanField(default=False)
    criada_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.CheckConstraint(
            condition=(models.Q(chamado__isnull=True, alerta__isnull=False) |
                       models.Q(chamado__isnull=False, alerta__isnull=True)),
            name='notificacao_origem_unica',
        )]
        verbose_name = 'Notificação'
        verbose_name_plural = 'Notificações'
        ordering = ['-criada_em']

    @property
    def destino(self):
        if self.alerta_id:
            return reverse('infra:detalhe', args=[self.alerta.incidente.servidor_id])
        return reverse('chamados:chamado_detail', args=[self.chamado_id])

    def __str__(self):
        return f"Para {self.destinatario}: {self.mensagem}"
