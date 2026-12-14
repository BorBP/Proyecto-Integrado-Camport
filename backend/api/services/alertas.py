import logging
import threading
import time
from dataclasses import dataclass

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
from shapely.geometry import Point, Polygon

from api.models import Alerta, AlertaUsuario, Animal

logger = logging.getLogger(__name__)

COOLDOWN_VITALS = 40
COOLDOWN_PERIMETER = 30
CLEANUP_INTERVAL = 300

TEMP_MAX_NORMAL = 40.0
TEMP_MIN_NORMAL = 37.5
BPM_MAX_NORMAL = 120
BPM_MIN_NORMAL = 40


@dataclass(frozen=True)
class AlertCandidate:
    """Representa una alerta candidata detectada sobre telemetría evaluada."""

    category: str
    tipo_alerta: str
    subtipo: str
    cooldown_seconds: int
    valor: float | int | None = None
    geocerca_nombre: str | None = None

    def build_message(self, animal_label):
        if self.subtipo == 'FIEBRE':
            return f'Fiebre detectada: {self.valor}°C (Animal: {animal_label})'
        if self.subtipo == 'HIPOTERMIA':
            return f'Hipotermia detectada: {self.valor}°C (Animal: {animal_label})'
        if self.subtipo == 'AGITACION':
            return f'Frecuencia cardíaca alta: {self.valor} lpm (Animal: {animal_label})'
        if self.subtipo == 'BAJO_ESTIMULO':
            return f'Frecuencia cardíaca baja: {self.valor} lpm (Animal: {animal_label})'
        return f'Animal {animal_label} fuera de geocerca "{self.geocerca_nombre}"'


class AlertCooldownTracker:
    """Controla el cooldown anti-spam por collar y categoría de forma thread-safe."""

    def __init__(self, *, cleanup_interval=CLEANUP_INTERVAL, max_cooldown=COOLDOWN_VITALS, clock=time.time):
        self._cooldowns = {}
        self._lock = threading.Lock()
        self._clock = clock
        self._cleanup_interval = cleanup_interval
        self._max_cooldown = max_cooldown
        self._last_cleanup = self._clock()

    def _cleanup_expired_locked(self, now):
        if now - self._last_cleanup < self._cleanup_interval:
            return
        max_age = self._max_cooldown * 2
        expired = [key for key, ts in self._cooldowns.items() if now - ts > max_age]
        for key in expired:
            del self._cooldowns[key]
        if expired:
            logger.debug('Limpieza de cooldowns: %d registros expirados eliminados', len(expired))
        self._last_cleanup = now

    def can_send_alert(self, collar_id, alert_category, cooldown_seconds, *, now=None):
        """Indica si el cooldown expiró para (collar_id, alert_category) y registra el disparo."""
        current_time = self._clock() if now is None else now
        key = f'{collar_id}_{alert_category}'
        with self._lock:
            self._cleanup_expired_locked(current_time)
            last_alert_time = self._cooldowns.get(key)
            if last_alert_time is not None:
                elapsed = current_time - last_alert_time
                if elapsed < cooldown_seconds:
                    remaining = int(cooldown_seconds - elapsed)
                    logger.debug(
                        'Cooldown activo para %s (%s): %ds restantes',
                        collar_id,
                        alert_category,
                        remaining,
                    )
                    return False
            self._cooldowns[key] = current_time
        return True


default_cooldown_tracker = AlertCooldownTracker()


def evaluar_telemetria(telemetria_data, geocerca):
    """Evalúa umbrales R10 de forma pura y devuelve las alertas candidatas."""
    if geocerca is None:
        return []

    candidatas = []
    temp = telemetria_data['temperatura_corporal']
    if temp > TEMP_MAX_NORMAL:
        candidatas.append(
            AlertCandidate(
                category='temp',
                tipo_alerta='TEMPERATURA',
                subtipo='FIEBRE',
                cooldown_seconds=COOLDOWN_VITALS,
                valor=float(temp),
            )
        )
    elif temp < TEMP_MIN_NORMAL:
        candidatas.append(
            AlertCandidate(
                category='temp',
                tipo_alerta='TEMPERATURA',
                subtipo='HIPOTERMIA',
                cooldown_seconds=COOLDOWN_VITALS,
                valor=float(temp),
            )
        )

    fc = telemetria_data['frecuencia_cardiaca']
    if fc > BPM_MAX_NORMAL:
        candidatas.append(
            AlertCandidate(
                category='bpm',
                tipo_alerta='FRECUENCIA',
                subtipo='AGITACION',
                cooldown_seconds=COOLDOWN_VITALS,
                valor=int(fc),
            )
        )
    elif fc < BPM_MIN_NORMAL:
        candidatas.append(
            AlertCandidate(
                category='bpm',
                tipo_alerta='FRECUENCIA',
                subtipo='BAJO_ESTIMULO',
                cooldown_seconds=COOLDOWN_VITALS,
                valor=int(fc),
            )
        )

    if getattr(geocerca, 'activa', False) and geocerca.coordenadas:
        polygon_coords = [(coord['lng'], coord['lat']) for coord in geocerca.coordenadas]
        if len(polygon_coords) >= 3:
            polygon = Polygon(polygon_coords)
            point = Point(telemetria_data['longitud'], telemetria_data['latitud'])
            if not polygon.contains(point):
                candidatas.append(
                    AlertCandidate(
                        category='perimeter',
                        tipo_alerta='PERIMETRO',
                        subtipo='FUGA',
                        cooldown_seconds=COOLDOWN_PERIMETER,
                        geocerca_nombre=geocerca.nombre,
                    )
                )

    return candidatas


@transaction.atomic
def procesar_alertas(telemetria_data, *, cooldown_tracker=None, now=None):
    """Evalúa telemetría, aplica cooldown R11, guarda alertas y notifica usuarios activos."""
    tracker = cooldown_tracker or default_cooldown_tracker
    collar_id = telemetria_data.get('collar_id')

    try:
        animal = Animal.objects.select_related('geocerca').get(collar_id=collar_id)
    except Animal.DoesNotExist:
        logger.warning('Animal no encontrado al evaluar alertas: %s', collar_id or 'UNKNOWN')
        return []

    candidatas = evaluar_telemetria(telemetria_data, animal.geocerca)
    if not candidatas:
        return []

    disparadas = [
        c
        for c in candidatas
        if tracker.can_send_alert(animal.collar_id, c.category, c.cooldown_seconds, now=now)
    ]
    if not disparadas:
        return []

    User = get_user_model()
    # Excluye cuentas de servicio de ingesta (no staff con permiso add_telemetria) e inactivos
    usuarios = list(
        User.objects.filter(is_active=True)
        .exclude(Q(is_staff=False, user_permissions__codename='add_telemetria'))
        .distinct()
    )

    animal_label = animal.display_id or animal.collar_id
    alertas_emitidas = []

    for candidate in disparadas:
        mensaje = candidate.build_message(animal_label)
        alerta = Alerta.objects.create(
            animal=animal,
            tipo_alerta=candidate.tipo_alerta,
            mensaje=mensaje,
            valor_registrado=candidate.valor,
        )
        if usuarios:
            AlertaUsuario.objects.bulk_create(
                [
                    AlertaUsuario(alerta=alerta, usuario=usuario, leido=False)
                    for usuario in usuarios
                ]
            )
        logger.info(
            'Alerta %s/%s registrada para %s (%d usuarios notificados)',
            candidate.tipo_alerta,
            candidate.subtipo,
            animal.collar_id,
            len(usuarios),
        )
        evento = {
            'tipo': candidate.tipo_alerta,
            'subtipo': candidate.subtipo,
            'mensaje': mensaje,
            'collar_id': animal.collar_id,
        }
        if candidate.valor is not None:
            evento['valor'] = candidate.valor
        if candidate.geocerca_nombre is not None:
            evento['geocerca'] = candidate.geocerca_nombre
        alertas_emitidas.append(evento)

    return alertas_emitidas
