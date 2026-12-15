import logging

from django.conf import settings
from django.db.models import Count, OuterRef, Subquery
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action, api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny, IsAdminUser, IsAuthenticated
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import RefreshToken

from .models import Alerta, AlertaUsuario, Animal, Geocerca, Reporte, Telemetria, User
from .pagination import OptionalPageNumberPagination
from .permissions import CanCreateTelemetria, IsAdminOrReadOnly
from .serializers import (
    AlertaSerializer,
    AlertaUsuarioSerializer,
    AnimalSerializer,
    GeocercaSerializer,
    ReporteSerializer,
    TelemetriaSerializer,
    UserSerializer,
)
from .services.demo import obtener_usuario_demo
from .services.reportes import (
    calcular_estadisticas_reportes,
    construir_csv_reportes,
    parse_date_bound,
    resolver_alerta_con_reporte,
)

logger = logging.getLogger(__name__)


def _apply_date_range(queryset, params, *, field_name, start_key='desde', end_key='hasta'):
    """Aplica filtro inclusivo de fechas desde/hasta al queryset indicado."""
    desde_dt = parse_date_bound(params.get(start_key), is_end=False, field_name=start_key)
    hasta_dt = parse_date_bound(params.get(end_key), is_end=True, field_name=end_key)
    if desde_dt is not None:
        queryset = queryset.filter(**{f'{field_name}__gte': desde_dt})
    if hasta_dt is not None:
        queryset = queryset.filter(**{f'{field_name}__lte': hasta_dt})
    return queryset


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def demo_login(request):
    """Entrega tokens de una cuenta ficticia. No existe fuera de la demo pública."""
    if not settings.DEMO_MODE:
        raise Http404

    rol = request.data.get('rol') if isinstance(request.data, dict) else None
    user = obtener_usuario_demo(rol)
    if user is None:
        return Response({'detail': 'Rol de demo inválido'}, status=status.HTTP_400_BAD_REQUEST)

    refresh = RefreshToken.for_user(user)
    return Response({'access': str(refresh.access_token), 'refresh': str(refresh)})


class UserViewSet(viewsets.ModelViewSet):
    queryset = User.objects.all().order_by('id')
    serializer_class = UserSerializer
    permission_classes = [IsAdminUser]
    pagination_class = OptionalPageNumberPagination

    def get_permissions(self):
        # Solo el perfil propio queda abierto a trabajadores; el listado expone RUT y domicilio (R07)
        if self.action == 'me':
            return [IsAuthenticated()]
        return [IsAdminUser()]

    @action(detail=False, methods=['get'])
    def me(self, request):
        serializer = self.get_serializer(request.user)
        return Response(serializer.data)


class AnimalViewSet(viewsets.ModelViewSet):
    queryset = Animal.objects.all()
    serializer_class = AnimalSerializer
    permission_classes = [IsAuthenticated, IsAdminOrReadOnly]
    pagination_class = OptionalPageNumberPagination

    def get_queryset(self):
        # Subconsultas para evitar escanear toda la tabla Telemetria y eliminar 6N+2 consultas
        latest_telemetry = Telemetria.objects.filter(
            animal=OuterRef('pk')
        ).order_by('-timestamp', '-id')

        queryset = (
            Animal.objects.select_related('geocerca', 'agregado_por')
            .annotate(
                latest_latitud=Subquery(latest_telemetry.values('latitud')[:1]),
                latest_longitud=Subquery(latest_telemetry.values('longitud')[:1]),
                latest_temperatura_corporal=Subquery(latest_telemetry.values('temperatura_corporal')[:1]),
                latest_frecuencia_cardiaca=Subquery(latest_telemetry.values('frecuencia_cardiaca')[:1]),
            )
            .order_by('collar_id')
        )

        tipo_animal = self.request.query_params.get('tipo_animal')
        if tipo_animal:
            queryset = queryset.filter(tipo_animal=tipo_animal)
        geocerca_id = self.request.query_params.get('geocerca')
        if geocerca_id:
            queryset = queryset.filter(geocerca_id=geocerca_id)
        return queryset

    def perform_create(self, serializer):
        serializer.save(agregado_por=self.request.user)

    @action(detail=True, methods=['get'])
    def telemetria_reciente(self, request, pk=None):
        animal = self.get_object()
        telemetria = animal.telemetria.order_by('-timestamp', '-id').first()
        if telemetria:
            serializer = TelemetriaSerializer(telemetria)
            return Response(serializer.data)
        return Response({'detail': 'No hay datos de telemetría'}, status=status.HTTP_404_NOT_FOUND)


class TelemetriaViewSet(mixins.CreateModelMixin, viewsets.ReadOnlyModelViewSet):
    queryset = Telemetria.objects.all()
    serializer_class = TelemetriaSerializer
    permission_classes = [IsAuthenticated, CanCreateTelemetria]
    pagination_class = OptionalPageNumberPagination

    def get_queryset(self):
        queryset = Telemetria.objects.select_related('animal')
        animal_id = self.request.query_params.get('animal')
        if animal_id:
            queryset = queryset.filter(animal_id=animal_id)
        return _apply_date_range(queryset, self.request.query_params, field_name='timestamp')


class GeocercaViewSet(viewsets.ModelViewSet):
    queryset = Geocerca.objects.all()
    serializer_class = GeocercaSerializer
    permission_classes = [IsAuthenticated, IsAdminOrReadOnly]
    pagination_class = OptionalPageNumberPagination

    def get_queryset(self):
        queryset = (
            Geocerca.objects.select_related('creado_por')
            .annotate(_animales_count=Count('animales'))
            .order_by('id')
        )
        activa = self.request.query_params.get('activa')
        if activa is not None:
            queryset = queryset.filter(activa=activa.lower() == 'true')
        return queryset

    def perform_create(self, serializer):
        serializer.save(creado_por=self.request.user)

    @action(detail=False, methods=['get'])
    def activa(self, request):
        geocerca = self.get_queryset().filter(activa=True).first()
        if geocerca:
            serializer = self.get_serializer(geocerca)
            return Response(serializer.data)
        return Response({'detail': 'No hay geocerca activa'}, status=status.HTTP_404_NOT_FOUND)


class AlertaViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Alerta.objects.all()
    serializer_class = AlertaSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = OptionalPageNumberPagination

    def get_queryset(self):
        queryset = Alerta.objects.select_related('animal')
        resuelta = self.request.query_params.get('resuelta')
        if resuelta is not None:
            queryset = queryset.filter(resuelta=resuelta.lower() == 'true')
        tipo_alerta = self.request.query_params.get('tipo_alerta')
        if tipo_alerta:
            queryset = queryset.filter(tipo_alerta=tipo_alerta)
        animal_id = self.request.query_params.get('animal')
        if animal_id:
            queryset = queryset.filter(animal_id=animal_id)
        return _apply_date_range(queryset, self.request.query_params, field_name='timestamp')

    @action(detail=True, methods=['post'])
    def resolver(self, request, pk=None):
        """Marca una alerta como resuelta de forma atómica e idempotente."""
        alerta = resolver_alerta_con_reporte(
            alerta=self.get_object(),
            usuario=request.user,
            observaciones=request.data.get('observaciones', ''),
        )
        serializer = self.get_serializer(alerta)
        return Response(serializer.data)

    @action(detail=False, methods=['get'])
    def activas(self, request):
        """Obtiene solo las alertas activas (no resueltas)."""
        alertas = self.get_queryset().filter(resuelta=False)
        serializer = self.get_serializer(alertas, many=True)
        return Response(serializer.data)


class AlertaUsuarioViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AlertaUsuarioSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = OptionalPageNumberPagination

    def get_queryset(self):
        queryset = (
            AlertaUsuario.objects.select_related('alerta', 'alerta__animal', 'usuario')
            .filter(usuario=self.request.user, eliminada=False)
            .order_by('-alerta__timestamp', '-id')
        )
        leido = self.request.query_params.get('leido')
        if leido is not None:
            queryset = queryset.filter(leido=leido.lower() == 'true')
        tipo_alerta = self.request.query_params.get('tipo_alerta')
        if tipo_alerta:
            queryset = queryset.filter(alerta__tipo_alerta=tipo_alerta)
        animal_id = self.request.query_params.get('animal')
        if animal_id:
            queryset = queryset.filter(alerta__animal_id=animal_id)
        return _apply_date_range(queryset, self.request.query_params, field_name='alerta__timestamp')

    @action(detail=True, methods=['post'])
    def marcar_leido(self, request, pk=None):
        alerta_usuario = self.get_object()
        if not alerta_usuario.leido:
            alerta_usuario.leido = True
            if alerta_usuario.fecha_lectura is None:
                alerta_usuario.fecha_lectura = timezone.now()
            alerta_usuario.save(update_fields=['leido', 'fecha_lectura'])
        serializer = self.get_serializer(alerta_usuario)
        return Response(serializer.data)

    @action(detail=False, methods=['get'])
    def no_leidas(self, request):
        no_leidas = self.get_queryset().filter(leido=False)
        serializer = self.get_serializer(no_leidas, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['post'])
    def eliminar(self, request, pk=None):
        """Elimina una alerta (marca como eliminada sin borrar el registro)."""
        alerta_usuario = self.get_object()
        if not alerta_usuario.eliminada:
            alerta_usuario.eliminada = True
            alerta_usuario.save(update_fields=['eliminada'])
        return Response({'status': 'Alerta eliminada'})

    @action(detail=True, methods=['post'])
    def resolver_y_reportar(self, request, pk=None):
        """Marca la alerta como leída, resuelta y genera su reporte idempotente."""
        alerta_usuario = self.get_object()
        resolver_alerta_con_reporte(
            alerta=alerta_usuario.alerta,
            usuario=request.user,
            observaciones=request.data.get('observaciones', ''),
            alerta_usuario=alerta_usuario,
        )
        return Response({'status': 'Alerta resuelta y enviada a reportes'})


class ReporteViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ReporteSerializer
    permission_classes = [IsAuthenticated]
    queryset = Reporte.objects.all()
    pagination_class = OptionalPageNumberPagination

    def get_queryset(self):
        queryset = Reporte.objects.select_related('alerta', 'alerta__animal', 'generado_por')
        tipo_alerta = self.request.query_params.get('tipo_alerta')
        if tipo_alerta:
            queryset = queryset.filter(alerta__tipo_alerta=tipo_alerta)
        animal_id = self.request.query_params.get('animal')
        if animal_id:
            queryset = queryset.filter(alerta__animal_id=animal_id)
        return _apply_date_range(queryset, self.request.query_params, field_name='fecha_generacion')

    def _csv_response(self, csv_content, filename_prefix):
        response = HttpResponse(csv_content, content_type='text/csv; charset=utf-8')
        timestamp_str = timezone.now().strftime('%Y%m%d_%H%M%S')
        response['Content-Disposition'] = f'attachment; filename="{filename_prefix}_{timestamp_str}.csv"'
        return response

    @action(detail=False, methods=['get', 'post'])
    def exportar_csv(self, request):
        """Exporta reportes en CSV; solo POST marca registros como exportados."""
        mark_exported = request.method == 'POST'
        csv_content = construir_csv_reportes(self.get_queryset(), mark_exported=mark_exported)
        return self._csv_response(csv_content, 'reportes_camport')

    @action(detail=False, methods=['post'])
    def exportar_csv_filtrado(self, request):
        """Exporta reportes filtrados en CSV validando fechas inclusivas y protegiendo fórmulas."""
        fecha_desde = request.data.get('fecha_desde') or request.data.get('fecha_inicio')
        fecha_hasta = request.data.get('fecha_hasta') or request.data.get('fecha_fin')
        tipo_alerta = request.data.get('tipo_alerta')
        animal_id = request.data.get('animal_id') or request.data.get('animal')

        reportes = self.get_queryset()
        desde_dt = parse_date_bound(fecha_desde, is_end=False, field_name='fecha_desde')
        hasta_dt = parse_date_bound(fecha_hasta, is_end=True, field_name='fecha_hasta')

        if desde_dt is not None:
            reportes = reportes.filter(fecha_generacion__gte=desde_dt)
        if hasta_dt is not None:
            reportes = reportes.filter(fecha_generacion__lte=hasta_dt)
        if tipo_alerta:
            reportes = reportes.filter(alerta__tipo_alerta=tipo_alerta)
        if animal_id:
            reportes = reportes.filter(alerta__animal__collar_id=animal_id)

        csv_content = construir_csv_reportes(reportes, mark_exported=True)
        return self._csv_response(csv_content, 'reportes_camport_filtrado')

    @action(detail=False, methods=['get'])
    def estadisticas(self, request):
        """KPIs analíticos en un paso SQL: alertas, MTTR y telemetría por especie."""
        fecha_inicio = request.query_params.get('fecha_inicio') or request.query_params.get('desde')
        fecha_fin = request.query_params.get('fecha_fin') or request.query_params.get('hasta')
        data = calcular_estadisticas_reportes(
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
        )
        return Response(data)

@api_view(['POST'])
@permission_classes([IsAdminUser])
def simulate_emergency(request, collar_id, emergency_type):
    """Ruta exclusiva de desarrollo para simular emergencias en demos (R06)."""
    if not settings.DEBUG:
        raise Http404

    animal = get_object_or_404(Animal, collar_id=collar_id)
    try:
        last_telemetria = animal.telemetria.first()
        if not last_telemetria:
            return Response({'error': 'No hay telemetría previa'}, status=status.HTTP_400_BAD_REQUEST)

        if emergency_type == 'fiebre':
            temperatura = 41.5
            frecuencia = last_telemetria.frecuencia_cardiaca
            lat = last_telemetria.latitud
            lng = last_telemetria.longitud
        elif emergency_type == 'hipotermia':
            temperatura = 36.0
            frecuencia = last_telemetria.frecuencia_cardiaca
            lat = last_telemetria.latitud
            lng = last_telemetria.longitud
        elif emergency_type == 'taquicardia':
            temperatura = last_telemetria.temperatura_corporal
            frecuencia = 150
            lat = last_telemetria.latitud
            lng = last_telemetria.longitud
        elif emergency_type == 'perimetro':
            temperatura = last_telemetria.temperatura_corporal
            frecuencia = last_telemetria.frecuencia_cardiaca
            lat = last_telemetria.latitud + 0.01
            lng = last_telemetria.longitud + 0.01
        else:
            return Response({'error': 'Tipo de emergencia no válido'}, status=status.HTTP_400_BAD_REQUEST)

        telemetria = Telemetria.objects.create(
            animal=animal,
            latitud=lat,
            longitud=lng,
            temperatura_corporal=temperatura,
            frecuencia_cardiaca=frecuencia,
        )

        return Response({
            'success': True,
            'message': f'Emergencia {emergency_type} simulada para {collar_id}',
            'telemetria': TelemetriaSerializer(telemetria).data,
        })
    except Exception:
        logger.exception('Error interno al simular emergencia "%s" para %s', emergency_type, collar_id)
        return Response(
            {'error': 'Error interno al simular emergencia'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
