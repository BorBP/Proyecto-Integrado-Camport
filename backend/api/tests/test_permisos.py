import importlib
from contextlib import contextmanager

from django.test import override_settings
from django.urls import clear_url_caches
from ganadoproject import urls as root_urls
from rest_framework import status
from rest_framework.test import APITestCase

from api import urls as api_urls
from api.models import Telemetria
from api.serializers import AlertaUsuarioSerializer
from api.tests.factories import (
    POINT_INSIDE,
    create_admin,
    create_alerta,
    create_animal,
    create_geocerca,
    create_reporte,
    create_simulator_user,
    create_telemetria,
    create_trabajador,
)


@contextmanager
def reload_urls_with_debug(debug_value):
    """Recarga las rutas con DEBUG ajustado para verificar rutas condicionales."""
    with override_settings(DEBUG=debug_value):
        clear_url_caches()
        importlib.reload(api_urls)
        importlib.reload(root_urls)
        clear_url_caches()
        try:
            yield
        finally:
            pass
    clear_url_caches()
    importlib.reload(api_urls)
    importlib.reload(root_urls)
    clear_url_caches()


class SimulateEmergencyPermissionTests(APITestCase):
    def setUp(self):
        self.admin = create_admin()
        self.trabajador = create_trabajador()
        self.geocerca = create_geocerca(creado_por=self.admin)
        self.animal = create_animal(
            collar_id='OVINO-EMERG-01',
            geocerca=self.geocerca,
            agregado_por=self.admin,
        )
        create_telemetria(animal=self.animal)

    def test_simulate_emergency_not_registered_when_debug_false(self):
        with reload_urls_with_debug(False):
            self.client.force_authenticate(user=self.admin)
            resp = self.client.post(f'/api/simulate_emergency/{self.animal.collar_id}/fiebre/')
            self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
            self.assertEqual(Telemetria.objects.count(), 1)

    def test_simulate_emergency_role_enforcement_when_debug_true(self):
        url = f'/api/simulate_emergency/{self.animal.collar_id}/fiebre/'
        with reload_urls_with_debug(True):
            # Anónimo -> 401 y sin crear telemetría
            self.client.force_authenticate(user=None)
            resp_anon = self.client.post(url)
            self.assertEqual(resp_anon.status_code, status.HTTP_401_UNAUTHORIZED)
            self.assertEqual(Telemetria.objects.count(), 1)

            # Trabajador -> 403 y sin crear telemetría
            self.client.force_authenticate(user=self.trabajador)
            resp_worker = self.client.post(url)
            self.assertEqual(resp_worker.status_code, status.HTTP_403_FORBIDDEN)
            self.assertEqual(Telemetria.objects.count(), 1)

            # Administrador -> 200 y crea telemetría
            self.client.force_authenticate(user=self.admin)
            resp_admin = self.client.post(url)
            self.assertEqual(resp_admin.status_code, status.HTTP_200_OK)
            self.assertTrue(resp_admin.data['success'])
            self.assertEqual(Telemetria.objects.count(), 2)

            # Collar inexistente -> 404 (no 500)
            resp_missing = self.client.post('/api/simulate_emergency/NO-EXISTE/fiebre/')
            self.assertEqual(resp_missing.status_code, status.HTTP_404_NOT_FOUND)

            # Tipo inválido -> 400
            resp_invalid = self.client.post(f'/api/simulate_emergency/{self.animal.collar_id}/desconocido/')
            self.assertEqual(resp_invalid.status_code, status.HTTP_400_BAD_REQUEST)


class RoleMatrixPermissionTests(APITestCase):
    def setUp(self):
        self.admin = create_admin()
        self.trabajador = create_trabajador()
        self.otro_trabajador = create_trabajador()
        self.simulator = create_simulator_user()

        self.geocerca = create_geocerca(creado_por=self.admin, activa=True)
        self.animal = create_animal(
            collar_id='OVINO-RBAC-01',
            geocerca=self.geocerca,
            agregado_por=self.admin,
        )
        self.telemetria = create_telemetria(animal=self.animal)
        self.alerta = create_alerta(
            animal=self.animal,
            usuarios=[self.admin, self.trabajador, self.otro_trabajador],
        )
        self.alerta_usuario_trabajador = self.alerta.usuarios_notificados.get(usuario=self.trabajador)
        self.alerta_usuario_otro = self.alerta.usuarios_notificados.get(usuario=self.otro_trabajador)
        self.alerta_resuelta = create_alerta(
            animal=self.animal,
            tipo_alerta='FRECUENCIA',
            mensaje='Pulso alto',
            resuelta=True,
            valor_registrado=140,
        )
        self.reporte = create_reporte(alerta=self.alerta_resuelta, generado_por=self.admin)

    def _request(self, user, method, url, data=None):
        self.client.force_authenticate(user=user)
        fn = getattr(self.client, method)
        return fn(url, data=data, format='json') if data is not None else fn(url)

    def test_users_matrix(self):
        new_user_payload = {
            'username': 'nuevo_operario',
            'email': 'nuevo@camport.test',
            'RUT': '20123456-7',
            'domicilio': 'Fundo Sur 12',
            'sexo': 'M',
            'fecha_nacimiento': '1992-03-10',
            'is_staff': False,
            'password': 'PasswordSegura!1',
        }
        cases = [
            ('anon_list', None, 'get', '/api/users/', None, status.HTTP_401_UNAUTHORIZED),
            ('anon_me', None, 'get', '/api/users/me/', None, status.HTTP_401_UNAUTHORIZED),
            ('worker_list', self.trabajador, 'get', '/api/users/', None, status.HTTP_403_FORBIDDEN),
            ('worker_retrieve', self.trabajador, 'get', f'/api/users/{self.admin.id}/', None, status.HTTP_403_FORBIDDEN),
            ('worker_create', self.trabajador, 'post', '/api/users/', new_user_payload, status.HTTP_403_FORBIDDEN),
            ('worker_patch', self.trabajador, 'patch', f'/api/users/{self.trabajador.id}/', {'domicilio': 'Otro'}, status.HTTP_403_FORBIDDEN),
            ('worker_delete', self.trabajador, 'delete', f'/api/users/{self.otro_trabajador.id}/', None, status.HTTP_403_FORBIDDEN),
            ('worker_me', self.trabajador, 'get', '/api/users/me/', None, status.HTTP_200_OK),
            ('admin_list', self.admin, 'get', '/api/users/', None, status.HTTP_200_OK),
            ('admin_me', self.admin, 'get', '/api/users/me/', None, status.HTTP_200_OK),
            ('admin_create', self.admin, 'post', '/api/users/', new_user_payload, status.HTTP_201_CREATED),
            ('admin_patch', self.admin, 'patch', f'/api/users/{self.otro_trabajador.id}/', {'domicilio': 'Actualizado'}, status.HTTP_200_OK),
            ('admin_delete', self.admin, 'delete', f'/api/users/{self.otro_trabajador.id}/', None, status.HTTP_204_NO_CONTENT),
        ]
        for label, user, method, url, payload, expected in cases:
            with self.subTest(case=label):
                resp = self._request(user, method, url, payload)
                self.assertEqual(resp.status_code, expected)

    def test_animales_and_geocercas_matrix(self):
        animal_payload = {
            'collar_id': 'BOVINO-NEW-01',
            'tipo_animal': 'BOVINO',
            'raza': 'Angus',
            'edad': 4,
            'peso_kg': 450.0,
            'sexo': 'M',
            'color': 'Negro',
            'geocerca': self.geocerca.id,
        }
        geocerca_payload = {
            'nombre': 'Potrero Nuevo',
            'coordenadas': self.geocerca.coordenadas,
            'activa': True,
        }
        cases = [
            ('anon_animales', None, 'get', '/api/animales/', None, status.HTTP_401_UNAUTHORIZED),
            ('worker_animales_get', self.trabajador, 'get', '/api/animales/', None, status.HTTP_200_OK),
            ('worker_animales_post', self.trabajador, 'post', '/api/animales/', animal_payload, status.HTTP_403_FORBIDDEN),
            ('worker_animales_patch', self.trabajador, 'patch', f'/api/animales/{self.animal.collar_id}/', {'peso_kg': 70.0}, status.HTTP_403_FORBIDDEN),
            ('worker_animales_delete', self.trabajador, 'delete', f'/api/animales/{self.animal.collar_id}/', None, status.HTTP_403_FORBIDDEN),
            ('admin_animales_post', self.admin, 'post', '/api/animales/', animal_payload, status.HTTP_201_CREATED),
            ('admin_animales_patch', self.admin, 'patch', f'/api/animales/{self.animal.collar_id}/', {'peso_kg': 71.0}, status.HTTP_200_OK),
            ('admin_animales_delete', self.admin, 'delete', '/api/animales/BOVINO-NEW-01/', None, status.HTTP_204_NO_CONTENT),
            ('anon_geocercas', None, 'get', '/api/geocercas/', None, status.HTTP_401_UNAUTHORIZED),
            ('worker_geocercas_get', self.trabajador, 'get', '/api/geocercas/', None, status.HTTP_200_OK),
            ('worker_geocercas_post', self.trabajador, 'post', '/api/geocercas/', geocerca_payload, status.HTTP_403_FORBIDDEN),
            ('worker_geocercas_patch', self.trabajador, 'patch', f'/api/geocercas/{self.geocerca.id}/', {'activa': False}, status.HTTP_403_FORBIDDEN),
            ('worker_geocercas_delete', self.trabajador, 'delete', f'/api/geocercas/{self.geocerca.id}/', None, status.HTTP_403_FORBIDDEN),
            ('admin_geocercas_post', self.admin, 'post', '/api/geocercas/', geocerca_payload, status.HTTP_201_CREATED),
            ('admin_geocercas_patch', self.admin, 'patch', f'/api/geocercas/{self.geocerca.id}/', {'activa': True}, status.HTTP_200_OK),
        ]
        for label, user, method, url, payload, expected in cases:
            with self.subTest(case=label):
                resp = self._request(user, method, url, payload)
                self.assertEqual(resp.status_code, expected)

    def test_telemetria_matrix(self):
        payload = {
            'animal': self.animal.collar_id,
            'latitud': POINT_INSIDE[0],
            'longitud': POINT_INSIDE[1],
            'temperatura_corporal': 38.6,
            'frecuencia_cardiaca': 78,
        }
        detail_url = f'/api/telemetria/{self.telemetria.id}/'
        cases = [
            ('anon_get', None, 'get', '/api/telemetria/', None, status.HTTP_401_UNAUTHORIZED),
            ('worker_get', self.trabajador, 'get', '/api/telemetria/', None, status.HTTP_200_OK),
            ('worker_post', self.trabajador, 'post', '/api/telemetria/', payload, status.HTTP_403_FORBIDDEN),
            ('worker_put', self.trabajador, 'put', detail_url, payload, status.HTTP_403_FORBIDDEN),
            ('worker_patch', self.trabajador, 'patch', detail_url, {'frecuencia_cardiaca': 80}, status.HTTP_403_FORBIDDEN),
            ('worker_delete', self.trabajador, 'delete', detail_url, None, status.HTTP_403_FORBIDDEN),
            ('admin_get', self.admin, 'get', '/api/telemetria/', None, status.HTTP_200_OK),
            ('admin_post', self.admin, 'post', '/api/telemetria/', payload, status.HTTP_201_CREATED),
            ('admin_put', self.admin, 'put', detail_url, payload, status.HTTP_405_METHOD_NOT_ALLOWED),
            ('admin_patch', self.admin, 'patch', detail_url, {'frecuencia_cardiaca': 81}, status.HTTP_405_METHOD_NOT_ALLOWED),
            ('admin_delete', self.admin, 'delete', detail_url, None, status.HTTP_405_METHOD_NOT_ALLOWED),
            ('simulator_post', self.simulator, 'post', '/api/telemetria/', payload, status.HTTP_201_CREATED),
        ]
        for label, user, method, url, data, expected in cases:
            with self.subTest(case=label):
                resp = self._request(user, method, url, data)
                self.assertEqual(resp.status_code, expected)

    def test_alertas_and_alertas_usuario_and_reportes_matrix(self):
        alerta_payload = {
            'animal': self.animal.collar_id,
            'tipo_alerta': 'TEMPERATURA',
            'mensaje': 'Falsa alerta',
        }
        reporte_payload = {
            'alerta': self.alerta.id,
            'observaciones': 'Intento directo',
        }
        cases = [
            ('anon_alertas', None, 'get', '/api/alertas/', None, status.HTTP_401_UNAUTHORIZED),
            ('worker_alertas_get', self.trabajador, 'get', '/api/alertas/', None, status.HTTP_200_OK),
            ('worker_alertas_post', self.trabajador, 'post', '/api/alertas/', alerta_payload, status.HTTP_405_METHOD_NOT_ALLOWED),
            ('worker_alertas_patch', self.trabajador, 'patch', f'/api/alertas/{self.alerta.id}/', {'resuelta': True}, status.HTTP_405_METHOD_NOT_ALLOWED),
            ('worker_alertas_delete', self.trabajador, 'delete', f'/api/alertas/{self.alerta.id}/', None, status.HTTP_405_METHOD_NOT_ALLOWED),
            ('admin_alertas_delete', self.admin, 'delete', f'/api/alertas/{self.alerta.id}/', None, status.HTTP_405_METHOD_NOT_ALLOWED),
            ('worker_alertas_resolver', self.trabajador, 'post', f'/api/alertas/{self.alerta.id}/resolver/', {'observaciones': 'Revisado'}, status.HTTP_200_OK),
            ('worker_au_list', self.trabajador, 'get', '/api/alertas-usuario/', None, status.HTTP_200_OK),
            ('worker_au_no_leidas', self.trabajador, 'get', '/api/alertas-usuario/no_leidas/', None, status.HTTP_200_OK),
            ('worker_au_post_forbidden_method', self.trabajador, 'post', '/api/alertas-usuario/', {'alerta': self.alerta.id, 'usuario': self.admin.id}, status.HTTP_405_METHOD_NOT_ALLOWED),
            ('worker_au_delete_forbidden_method', self.trabajador, 'delete', f'/api/alertas-usuario/{self.alerta_usuario_trabajador.id}/', None, status.HTTP_405_METHOD_NOT_ALLOWED),
            ('worker_au_other_user_404', self.trabajador, 'get', f'/api/alertas-usuario/{self.alerta_usuario_otro.id}/', None, status.HTTP_404_NOT_FOUND),
            ('worker_au_marcar_leido', self.trabajador, 'post', f'/api/alertas-usuario/{self.alerta_usuario_trabajador.id}/marcar_leido/', None, status.HTTP_200_OK),
            ('worker_au_eliminar', self.trabajador, 'post', f'/api/alertas-usuario/{self.alerta_usuario_trabajador.id}/eliminar/', None, status.HTTP_200_OK),
            ('worker_reportes_get', self.trabajador, 'get', '/api/reportes/', None, status.HTTP_200_OK),
            ('worker_reportes_post', self.trabajador, 'post', '/api/reportes/', reporte_payload, status.HTTP_405_METHOD_NOT_ALLOWED),
            ('worker_reportes_patch', self.trabajador, 'patch', f'/api/reportes/{self.reporte.id}/', {'observaciones': 'Edit'}, status.HTTP_405_METHOD_NOT_ALLOWED),
            ('worker_reportes_delete', self.trabajador, 'delete', f'/api/reportes/{self.reporte.id}/', None, status.HTTP_405_METHOD_NOT_ALLOWED),
            ('admin_reportes_delete', self.admin, 'delete', f'/api/reportes/{self.reporte.id}/', None, status.HTTP_405_METHOD_NOT_ALLOWED),
            ('worker_reportes_exportar', self.trabajador, 'get', '/api/reportes/exportar_csv/', None, status.HTTP_200_OK),
            ('worker_reportes_exportar_filtrado', self.trabajador, 'post', '/api/reportes/exportar_csv_filtrado/', {}, status.HTTP_200_OK),
        ]
        for label, user, method, url, data, expected in cases:
            with self.subTest(case=label):
                resp = self._request(user, method, url, data)
                self.assertEqual(resp.status_code, expected)

    def test_alerta_usuario_resolver_y_reportar_action(self):
        alerta_nueva = create_alerta(
            animal=self.animal,
            tipo_alerta='PERIMETRO',
            mensaje='Fuera de geocerca',
            usuarios=[self.trabajador],
        )
        au = alerta_nueva.usuarios_notificados.get(usuario=self.trabajador)
        resp = self._request(
            self.trabajador,
            'post',
            f'/api/alertas-usuario/{au.id}/resolver_y_reportar/',
            {'observaciones': 'Animal regresado al potrero'},
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        alerta_nueva.refresh_from_db()
        self.assertTrue(alerta_nueva.resuelta)

    def test_alerta_usuario_serializer_usuario_is_read_only(self):
        serializer = AlertaUsuarioSerializer()
        self.assertTrue(serializer.fields['usuario'].read_only)
