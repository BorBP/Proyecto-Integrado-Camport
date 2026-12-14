import json
import time
from datetime import timedelta
from unittest.mock import patch

from channels.testing import WebsocketCommunicator
from django.test import TransactionTestCase, override_settings
from ganadoproject.asgi import build_application
from rest_framework_simplejwt.tokens import AccessToken

from api.models import Telemetria
from api.tests.factories import (
    POINT_INSIDE,
    create_admin,
    create_animal,
    create_geocerca,
    create_simulator_user,
    create_trabajador,
)

ALLOWED_HEADERS = [
    (b'origin', b'http://localhost:3000'),
    (b'host', b'localhost:8000'),
]


@override_settings(ALLOWED_HOSTS=['localhost', '127.0.0.1'])
class WebSocketAuthAndValidationTests(TransactionTestCase):
    def setUp(self):
        self.admin = create_admin()
        self.trabajador = create_trabajador()
        self.simulator = create_simulator_user()
        self.geocerca = create_geocerca(creado_por=self.admin, activa=True)
        self.animal = create_animal(
            collar_id='OVINO-WS-01',
            geocerca=self.geocerca,
            agregado_por=self.admin,
        )

    def _make_token(self, user, lifetime=None):
        token = AccessToken.for_user(user)
        if lifetime is not None:
            token.set_exp(lifetime=lifetime)
        return str(token)

    def _valid_payload(self, **overrides):
        data = {
            'collar_id': self.animal.collar_id,
            'latitud': POINT_INSIDE[0],
            'longitud': POINT_INSIDE[1],
            'temperatura_corporal': 38.7,
            'frecuencia_cardiaca': 76,
        }
        data.update(overrides)
        return data

    async def _connect(self, *, token=None, headers=None, subprotocols=None):
        if subprotocols is None and token is not None:
            subprotocols = ['bearer', token]
        communicator = WebsocketCommunicator(
            build_application(),
            '/ws/telemetria/',
            headers=headers if headers is not None else list(ALLOWED_HEADERS),
            subprotocols=subprotocols or [],
        )
        connected, subprotocol = await communicator.connect()
        return communicator, connected, subprotocol

    async def test_rejects_connection_without_token(self):
        communicator, connected, _ = await self._connect()
        self.assertFalse(connected)
        await communicator.disconnect()

    async def test_rejects_connection_with_invalid_token(self):
        communicator, connected, _ = await self._connect(token='token-invalido-123')
        self.assertFalse(connected)
        await communicator.disconnect()

    async def test_rejects_connection_with_expired_token(self):
        expired_token = self._make_token(self.trabajador, lifetime=timedelta(seconds=-10))
        communicator, connected, _ = await self._connect(token=expired_token)
        self.assertFalse(connected)
        await communicator.disconnect()

    async def test_rejects_inactive_user_with_valid_token(self):
        token = self._make_token(self.trabajador)
        self.trabajador.is_active = False
        await self.trabajador.asave(update_fields=['is_active'])
        communicator, connected, _ = await self._connect(token=token)
        self.assertFalse(connected)
        await communicator.disconnect()

    async def test_rejects_disallowed_origin(self):
        token = self._make_token(self.trabajador)
        bad_headers = [
            (b'origin', b'http://evil.example.com'),
            (b'host', b'localhost:8000'),
        ]
        communicator, connected, _ = await self._connect(token=token, headers=bad_headers)
        self.assertFalse(connected)
        await communicator.disconnect()

    async def test_trabajador_connects_reads_broadcast_and_cannot_send_telemetry(self):
        worker_token = self._make_token(self.trabajador)
        sim_token = self._make_token(self.simulator)

        worker_ws, worker_ok, worker_proto = await self._connect(token=worker_token)
        self.assertTrue(worker_ok)
        # El servidor solo devuelve el nombre del subprotocolo y nunca el JWT
        self.assertEqual(worker_proto, 'bearer')

        # El trabajador intenta enviar telemetría -> rechazado sin guardar
        await worker_ws.send_json_to(self._valid_payload())
        err_resp = await worker_ws.receive_json_from()
        self.assertIn('error', err_resp)
        self.assertEqual(await Telemetria.objects.acount(), 0)

        # Cuenta de servicio autorizada envía telemetría -> se guarda y se difunde al trabajador
        sim_ws, sim_ok, sim_proto = await self._connect(token=sim_token)
        self.assertTrue(sim_ok)
        self.assertEqual(sim_proto, 'bearer')

        await sim_ws.send_json_to(self._valid_payload(temperatura_corporal=39.1, frecuencia_cardiaca=84))
        # El emisor recibe la difusión del grupo y la confirmación
        sim_msg_1 = await sim_ws.receive_json_from()
        sim_msg_2 = await sim_ws.receive_json_from()
        statuses = [m.get('status') for m in (sim_msg_1, sim_msg_2)]
        self.assertIn('success', statuses)

        broadcast = await worker_ws.receive_json_from()
        self.assertEqual(broadcast['collar_id'], self.animal.collar_id)
        self.assertAlmostEqual(broadcast['temperatura_corporal'], 39.1)
        self.assertEqual(broadcast['frecuencia_cardiaca'], 84)
        self.assertEqual(await Telemetria.objects.acount(), 1)

        await sim_ws.disconnect()
        await worker_ws.disconnect()

    async def test_mid_connection_expired_token_rejected_on_receive_and_broadcast(self):
        # Token que vence en 2 segundos para simular expiración con conexión abierta
        sim_token = self._make_token(self.simulator, lifetime=timedelta(seconds=2))
        worker_token = self._make_token(self.trabajador, lifetime=timedelta(seconds=2))

        sim_ws, sim_ok, _ = await self._connect(token=sim_token)
        worker_ws, worker_ok, _ = await self._connect(token=worker_token)
        self.assertTrue(sim_ok)
        self.assertTrue(worker_ok)

        future_time = time.time() + 120
        with patch('api.consumers.time.time', return_value=future_time):
            await sim_ws.send_json_to(self._valid_payload())
            output = await sim_ws.receive_output(timeout=2)
            self.assertEqual(output['type'], 'websocket.close')
            self.assertEqual(output['code'], 4001)
            self.assertEqual(await Telemetria.objects.acount(), 0)

        # Un segundo simulador con token vigente difunde -> trabajador vencido se cierra sin recibir
        fresh_sim_token = self._make_token(self.simulator, lifetime=timedelta(minutes=5))
        fresh_sim_ws, fresh_ok, _ = await self._connect(token=fresh_sim_token)
        self.assertTrue(fresh_ok)

        with patch('api.consumers.time.time', return_value=future_time):
            await fresh_sim_ws.send_json_to(self._valid_payload())
            # Worker expirado debe recibir cierre 4001 y NO los datos
            worker_out = await worker_ws.receive_output(timeout=2)
            self.assertEqual(worker_out['type'], 'websocket.close')
            self.assertEqual(worker_out['code'], 4001)

        await fresh_sim_ws.disconnect()
        await sim_ws.disconnect()
        await worker_ws.disconnect()

    async def test_invalid_telemetry_payloads_rejected_and_connection_stays_alive(self):
        sim_token = self._make_token(self.simulator)
        sim_ws, connected, _ = await self._connect(token=sim_token)
        self.assertTrue(connected)

        invalid_inputs = [
            ('malformed_json', '{not valid json'),
            ('non_object_json', '[1, 2, 3]'),
            ('missing_fields', json.dumps({'collar_id': self.animal.collar_id})),
            ('lat_too_high', json.dumps(self._valid_payload(latitud=91.0))),
            ('lat_too_low', json.dumps(self._valid_payload(latitud=-91.0))),
            ('lng_too_high', json.dumps(self._valid_payload(longitud=181.0))),
            ('temp_too_low', json.dumps(self._valid_payload(temperatura_corporal=-5.0))),
            ('temp_too_high', json.dumps(self._valid_payload(temperatura_corporal=60.0))),
            ('bpm_zero', json.dumps(self._valid_payload(frecuencia_cardiaca=0))),
            ('bpm_too_high', json.dumps(self._valid_payload(frecuencia_cardiaca=400))),
            ('nan_temp', '{"collar_id": "OVINO-WS-01", "latitud": -38.84, "longitud": -72.29, "temperatura_corporal": NaN, "frecuencia_cardiaca": 80}'),
            ('inf_lat', '{"collar_id": "OVINO-WS-01", "latitud": Infinity, "longitud": -72.29, "temperatura_corporal": 38.5, "frecuencia_cardiaca": 80}'),
            ('unknown_collar', json.dumps(self._valid_payload(collar_id='NO-EXISTE'))),
        ]

        for label, raw_payload in invalid_inputs:
            with self.subTest(case=label):
                await sim_ws.send_to(text_data=raw_payload)
                resp = await sim_ws.receive_json_from()
                self.assertIn('error', resp)
                # No debe exponer tracebacks ni excepciones internas de Django/JSON
                self.assertNotIn('DoesNotExist', resp['error'])
                self.assertNotIn('Traceback', resp['error'])
                self.assertNotIn('Expecting', resp['error'])

        self.assertEqual(await Telemetria.objects.acount(), 0)

        # Tras los rechazos, un mensaje válido en la MISMA conexión debe guardarse
        await sim_ws.send_json_to(self._valid_payload(temperatura_corporal=38.5, frecuencia_cardiaca=75))
        msg_1 = await sim_ws.receive_json_from()
        msg_2 = await sim_ws.receive_json_from()
        self.assertIn('success', [msg_1.get('status'), msg_2.get('status')])
        self.assertEqual(await Telemetria.objects.acount(), 1)

        await sim_ws.disconnect()
