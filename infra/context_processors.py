from .models import Servidor


def acesso_infra(request):
    usuario = request.user
    return {'infra_disponivel': usuario.is_superuser or Servidor.objects.visiveis(usuario).exists()}
