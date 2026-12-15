from django.test import override_settings
from rest_framework.test import APITestCase

from api.models import User

from .factories import create_user

URL = '/api/demo/login/'


class DemoLoginTests(APITestCase):
    def test_returns_404_when_demo_mode_is_off(self):
        response = self.client.post(URL, {'rol': 'administrador'}, format='json')
        self.assertEqual(response.status_code, 404)
        self.assertFalse(User.objects.exists())

    @override_settings(DEMO_MODE=True)
    def test_each_role_gets_only_its_own_permissions(self):
        for rol, is_staff in (('administrador', True), ('trabajador', False)):
            with self.subTest(rol=rol):
                tokens = self.client.post(URL, {'rol': rol}, format='json').data
                auth = {'HTTP_AUTHORIZATION': f'Bearer {tokens["access"]}'}
                me = self.client.get('/api/users/me/', **auth)
                self.assertEqual(me.data['is_staff'], is_staff)
                users = self.client.get('/api/users/', **auth)
                self.assertEqual(users.status_code, 200 if is_staff else 403)

    @override_settings(DEMO_MODE=True)
    def test_never_grants_superuser(self):
        create_user(username='admin', is_staff=True, is_superuser=True)
        self.client.post(URL, {'rol': 'administrador'}, format='json')
        self.assertFalse(User.objects.get(username='admin').is_superuser)

    @override_settings(DEMO_MODE=True)
    def test_restores_an_account_that_a_visitor_broke(self):
        create_user(username='admin', is_staff=False, is_active=False)
        response = self.client.post(URL, {'rol': 'administrador'}, format='json')
        self.assertEqual(response.status_code, 200)
        admin = User.objects.get(username='admin')
        self.assertTrue(admin.is_active and admin.is_staff)

    @override_settings(DEMO_MODE=True)
    def test_rejects_unknown_roles(self):
        for payload in ({}, {'rol': 'simulator'}, {'rol': ['administrador']}, ['administrador']):
            with self.subTest(payload=payload):
                response = self.client.post(URL, payload, format='json')
                self.assertEqual(response.status_code, 400)
        self.assertFalse(User.objects.exists())
