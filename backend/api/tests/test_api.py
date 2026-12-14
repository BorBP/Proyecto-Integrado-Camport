from rest_framework import status
from rest_framework.test import APITestCase

from api.tests.factories import (
    POINT_INSIDE,
    create_admin,
    create_animal,
    create_geocerca,
    create_telemetria,
    create_trabajador,
)


class AuthAndCoreAPITests(APITestCase):
    def setUp(self):
        self.password = 'ClaveSegura!2026'
        self.admin = create_admin(username='admin_api', password=self.password)
        self.trabajador = create_trabajador(username='trabajador_api', password=self.password)
        self.geocerca = create_geocerca(nombre='Potrero Norte', creado_por=self.admin, activa=True)
        self.animal = create_animal(
            collar_id='OVINO-API-01',
            tipo_animal='OVINO',
            geocerca=self.geocerca,
            agregado_por=self.admin,
        )
        self.telemetria = create_telemetria(
            animal=self.animal,
            latitud=POINT_INSIDE[0],
            longitud=POINT_INSIDE[1],
            temperatura_corporal=38.9,
            frecuencia_cardiaca=82,
        )

    def _authenticate(self, username, password=None):
        response = self.client.post(
            '/api/token/',
            {'username': username, 'password': password or self.password},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        token = response.data['access']
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        return response.data

    def test_jwt_login_success_and_refresh(self):
        tokens = self._authenticate(self.trabajador.username)
        self.assertIn('access', tokens)
        self.assertIn('refresh', tokens)

        refresh_resp = self.client.post(
            '/api/token/refresh/',
            {'refresh': tokens['refresh']},
            format='json',
        )
        self.assertEqual(refresh_resp.status_code, status.HTTP_200_OK)
        self.assertIn('access', refresh_resp.data)

    def test_jwt_login_invalid_credentials(self):
        response = self.client.post(
            '/api/token/',
            {'username': self.trabajador.username, 'password': 'wrong-password'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_users_me_requires_auth_and_returns_current_user(self):
        unauth = self.client.get('/api/users/me/')
        self.assertEqual(unauth.status_code, status.HTTP_401_UNAUTHORIZED)

        self._authenticate(self.trabajador.username)
        response = self.client.get('/api/users/me/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['username'], self.trabajador.username)
        self.assertFalse(response.data['is_staff'])
        self.assertNotIn('password', response.data)

    def test_animales_list_includes_latest_telemetry_and_geofence(self):
        self._authenticate(self.trabajador.username)
        response = self.client.get('/api/animales/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        item = response.data[0]
        self.assertEqual(item['collar_id'], self.animal.collar_id)
        self.assertEqual(item['geocerca_nombre'], self.geocerca.nombre)
        self.assertAlmostEqual(item['latitud'], POINT_INSIDE[0])
        self.assertAlmostEqual(item['longitud'], POINT_INSIDE[1])
        self.assertAlmostEqual(item['temperatura_corporal'], 38.9)
        self.assertEqual(item['frecuencia_cardiaca'], 82)

    def test_animal_telemetria_reciente_endpoint(self):
        self._authenticate(self.trabajador.username)
        response = self.client.get(f'/api/animales/{self.animal.collar_id}/telemetria_reciente/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertAlmostEqual(response.data['temperatura_corporal'], 38.9)
        self.assertEqual(response.data['frecuencia_cardiaca'], 82)

    def test_geocercas_list_and_active_endpoint(self):
        create_geocerca(nombre='Potrero Inactivo', creado_por=self.admin, activa=False)
        self._authenticate(self.trabajador.username)

        list_resp = self.client.get('/api/geocercas/')
        self.assertEqual(list_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(list_resp.data), 2)

        active_filter = self.client.get('/api/geocercas/?activa=true')
        self.assertEqual(active_filter.status_code, status.HTTP_200_OK)
        self.assertEqual(len(active_filter.data), 1)
        self.assertEqual(active_filter.data[0]['nombre'], self.geocerca.nombre)

        activa_resp = self.client.get('/api/geocercas/activa/')
        self.assertEqual(activa_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(activa_resp.data['nombre'], self.geocerca.nombre)
        self.assertEqual(activa_resp.data['animales_count'], 1)
