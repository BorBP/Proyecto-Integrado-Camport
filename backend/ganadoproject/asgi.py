"""Configuración ASGI de ganadoproject con validación de origen y JWT para WebSockets."""

import os

from django.core.asgi import get_asgi_application

# Inicializa Django antes de importar módulos que acceden a modelos o settings
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'ganadoproject.settings')
django_asgi_app = get_asgi_application()

from api.middleware import JWTAuthMiddleware  # noqa: E402
from api.routing import websocket_urlpatterns  # noqa: E402
from channels.routing import ProtocolTypeRouter, URLRouter  # noqa: E402
from channels.security.websocket import AllowedHostsOriginValidator  # noqa: E402


def build_application():
    """Construye la aplicación ASGI leyendo la configuración activa de ALLOWED_HOSTS."""
    return ProtocolTypeRouter({
        'http': django_asgi_app,
        'websocket': AllowedHostsOriginValidator(
            JWTAuthMiddleware(
                URLRouter(websocket_urlpatterns)
            )
        ),
    })


application = build_application()
