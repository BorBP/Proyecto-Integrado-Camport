import json
import logging
import time

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer

from api.models import Animal, Telemetria
from api.serializers import TelemetriaInputSerializer
from api.services.alertas import default_cooldown_tracker, procesar_alertas

logger = logging.getLogger(__name__)


def _reject_non_finite_json(constant):
    raise ValueError(f'Valor JSON no finito: {constant}')


class TelemetriaConsumer(AsyncWebsocketConsumer):
    cooldown_tracker = default_cooldown_tracker

    async def connect(self):
        """Acepta solo usuarios autenticados con JWT vigente y responde subprotocol='bearer'."""
        self._joined_group = False
        user = self.scope.get('user')
        self.token_exp = self.scope.get('token_exp')

        if not user or not user.is_authenticated or self._is_token_expired():
            await self.close(code=4001)
            return

        self.user = user
        self.can_send_telemetry = await self._user_can_send_telemetry(user)
        await self.channel_layer.group_add('telemetria', self.channel_name)
        self._joined_group = True
        # Nunca devolver el token en el subprotocolo de respuesta (T014)
        await self.accept(subprotocol='bearer')

    async def disconnect(self, close_code):
        """Desconecta el WebSocket."""
        if getattr(self, '_joined_group', False):
            await self.channel_layer.group_discard('telemetria', self.channel_name)
            self._joined_group = False

    def _is_token_expired(self):
        return self.token_exp is not None and time.time() >= float(self.token_exp)

    @database_sync_to_async
    def _user_can_send_telemetry(self, user):
        return bool(user.is_staff or user.has_perm('api.add_telemetria'))

    async def receive(self, text_data):
        """Recibe datos de telemetría autorizados, los valida y los procesa."""
        if self._is_token_expired():
            await self.close(code=4001)
            return

        if not getattr(self, 'can_send_telemetry', False):
            await self.send(text_data=json.dumps({
                'error': 'Permiso insuficiente para enviar telemetría',
            }))
            return

        try:
            data = json.loads(text_data, parse_constant=_reject_non_finite_json)
        except (ValueError, TypeError):
            await self.send(text_data=json.dumps({
                'error': 'Datos de telemetría inválidos',
            }))
            return

        if not isinstance(data, dict):
            await self.send(text_data=json.dumps({
                'error': 'Datos de telemetría inválidos',
            }))
            return

        try:
            telemetria = await self.save_telemetria(data)
            if telemetria is None:
                await self.send(text_data=json.dumps({
                    'error': 'Datos de telemetría inválidos',
                }))
                return

            alertas = await self.check_alerts(telemetria)

            await self.channel_layer.group_send(
                'telemetria',
                {
                    'type': 'telemetria_update',
                    'data': {
                        'collar_id': telemetria['collar_id'],
                        'tipo_animal': telemetria['tipo_animal'],
                        'latitud': telemetria['latitud'],
                        'longitud': telemetria['longitud'],
                        'temperatura_corporal': telemetria['temperatura_corporal'],
                        'frecuencia_cardiaca': telemetria['frecuencia_cardiaca'],
                        'timestamp': telemetria['timestamp'],
                        'alertas': alertas,
                    },
                },
            )

            await self.send(text_data=json.dumps({
                'status': 'success',
                'collar_id': telemetria['collar_id'],
                'alertas': alertas,
            }))
        except Exception:
            logger.exception('Error inesperado procesando telemetría por WebSocket')
            await self.send(text_data=json.dumps({
                'error': 'Error al procesar telemetría',
            }))

    async def telemetria_update(self, event):
        """Envía actualización de telemetría al cliente si su token sigue vigente."""
        if self._is_token_expired():
            if getattr(self, '_joined_group', False):
                await self.channel_layer.group_discard('telemetria', self.channel_name)
                self._joined_group = False
            await self.close(code=4001)
            return

        try:
            await self.send(text_data=json.dumps(event['data']))
        except Exception:
            logger.exception('Error enviando actualización de telemetría al cliente')

    @database_sync_to_async
    def save_telemetria(self, data):
        """Valida y guarda la telemetría en la base de datos."""
        serializer = TelemetriaInputSerializer(data=data)
        if not serializer.is_valid():
            return None

        validated = serializer.validated_data
        animal = Animal.objects.get(collar_id=validated['collar_id'])

        telemetria = Telemetria.objects.create(
            animal=animal,
            latitud=validated['latitud'],
            longitud=validated['longitud'],
            temperatura_corporal=validated['temperatura_corporal'],
            frecuencia_cardiaca=validated['frecuencia_cardiaca'],
        )

        return {
            'collar_id': animal.collar_id,
            'tipo_animal': animal.tipo_animal,
            'latitud': float(telemetria.latitud),
            'longitud': float(telemetria.longitud),
            'temperatura_corporal': float(telemetria.temperatura_corporal),
            'frecuencia_cardiaca': int(telemetria.frecuencia_cardiaca),
            'timestamp': telemetria.timestamp.isoformat(),
        }

    @database_sync_to_async
    def check_alerts(self, telemetria_data):
        """Delega evaluación y persistencia de alertas al servicio dedicado."""
        try:
            return procesar_alertas(
                telemetria_data,
                cooldown_tracker=self.cooldown_tracker,
            )
        except Exception:
            logger.exception(
                'Error procesando alertas para collar %s',
                telemetria_data.get('collar_id', 'UNKNOWN'),
            )
            return []
