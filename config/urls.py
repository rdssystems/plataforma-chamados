from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from infra.api import heartbeat

urlpatterns = [
    path('inframonitor/', include('infra.urls')),
    path('api/v1/agents/heartbeat/', heartbeat, name='infra_heartbeat'),
    path('admin/', admin.site.urls),
    path('', include('accounts.urls')),
    path('', include('plataformas.urls')),
    path('', include('chamados.urls')),
    path('', include('notificacoes.urls')),
    path('', include('dashboard.urls')),
    path('', include('relatorios.urls')),
    path('', include('chat.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
