from django.conf import settings
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AlertaUsuarioViewSet,
    AlertaViewSet,
    AnimalViewSet,
    GeocercaViewSet,
    ReporteViewSet,
    TelemetriaViewSet,
    UserViewSet,
    demo_login,
    simulate_emergency,
)

router = DefaultRouter()
router.register(r'users', UserViewSet)
router.register(r'animales', AnimalViewSet)
router.register(r'telemetria', TelemetriaViewSet)
router.register(r'geocercas', GeocercaViewSet)
router.register(r'alertas', AlertaViewSet)
router.register(r'alertas-usuario', AlertaUsuarioViewSet, basename='alerta-usuario')
router.register(r'reportes', ReporteViewSet)

urlpatterns = [
    path('', include(router.urls)),
    path('demo/login/', demo_login, name='demo_login'),
]

# La ruta de simulación solo existe en desarrollo (R06)
if settings.DEBUG:
    urlpatterns.append(
        path(
            'simulate_emergency/<str:collar_id>/<str:emergency_type>/',
            simulate_emergency,
            name='simulate_emergency',
        )
    )
