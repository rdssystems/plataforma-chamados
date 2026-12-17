from django.urls import path

from . import views

app_name = 'infra'
urlpatterns = [
    path('', views.painel, name='painel'),
    path('alertas/', views.alertas, name='alertas'),
    path('servidores/novo/', views.cadastro, name='novo'),
    path('servidores/<int:pk>/', views.detalhe, name='detalhe'),
    path('servidores/<int:pk>/editar/', views.cadastro, name='editar'),
    path('servidores/<int:pk>/agentes/<int:agente_id>/revogar/', views.revogar, name='revogar'),
]
