import csv
import io
import os
from datetime import UTC, date, datetime, timedelta
from unittest.mock import patch

from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from api.models import Alerta, Animal, Reporte, Telemetria, User
from api.tests.factories import (
    POINT_INSIDE,
    create_admin,
    create_alerta,
    create_animal,
    create_geocerca,
    create_reporte,
    create_telemetria,
    create_trabajador,
)


class QueryCountOptimizationTests(APITestCase):
    """Verifica ausencia de consultas N+1 y estabilidad de queries al crecer los datos."""

    def setUp(self):
        self.admin = create_admin()
        self.trabajador = create_trabajador()
        self.geocercas = [
            create_geocerca(nombre=f'Potrero Opt {i}', creado_por=self.admin, activa=(i == 0))
            for i in range(3)
        ]
        self.animales = []
        especies = ['OVINO', 'BOVINO', 'EQUINO']
        for idx in range(10):
            animal = create_animal(
                collar_id=f'OPT-{idx:03d}',
                tipo_animal=especies[idx % 3],
                geocerca=self.geocercas[idx % 3],
                agregado_por=self.admin,
            )
            self.animales.append(animal)
            # 5 lecturas por animal (50 filas en total)
            for step in range(5):
                create_telemetria(
                    animal=animal,
                    temperatura_corporal=38.0 + step * 0.2,
                    frecuencia_cardiaca=70 + step * 2,
                )

        for idx, animal in enumerate(self.animales[:6]):
            resuelta = idx % 2 == 0
            alerta = create_alerta(
                animal=animal,
                tipo_alerta='TEMPERATURA' if idx % 2 == 0 else 'FRECUENCIA',
                resuelta=resuelta,
                valor_registrado=41.0 if idx % 2 == 0 else 135,
                usuarios=[self.trabajador, self.admin],
            )
            if resuelta:
                alerta.fecha_resolucion = timezone.now()
                alerta.save(update_fields=['fecha_resolucion'])
                create_reporte(alerta=alerta, generado_por=self.admin, observaciones=f'Obs {idx}')

    def test_animales_list_constant_queries_no_n_plus_one(self):
        self.client.force_authenticate(user=self.trabajador)
        with CaptureQueriesContext(connection) as ctx:
            resp = self.client.get('/api/animales/')

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(resp.data), 10)
        self.assertLessEqual(
            len(ctx),
            4,
            f'Se esperaban <= 4 queries constantes en /api/animales/, ejecutadas {len(ctx)}',
        )
        # Verifica que la telemetría más reciente corresponda a la última lectura (step=4)
        by_collar = {item['collar_id']: item for item in resp.data}
        self.assertAlmostEqual(by_collar['OPT-000']['temperatura_corporal'], 38.8)
        self.assertEqual(by_collar['OPT-000']['frecuencia_cardiaca'], 78)

    def test_other_viewsets_constant_queries_no_n_plus_one(self):
        self.client.force_authenticate(user=self.trabajador)
        endpoints = [
            '/api/geocercas/',
            '/api/alertas/',
            '/api/alertas-usuario/',
            '/api/reportes/',
        ]
        for url in endpoints:
            with self.subTest(url=url):
                with CaptureQueriesContext(connection) as ctx:
                    resp = self.client.get(url)
                self.assertEqual(resp.status_code, status.HTTP_200_OK)
                self.assertLessEqual(
                    len(ctx),
                    4,
                    f'N+1 detectado en {url}: {len(ctx)} queries',
                )

    def test_optional_pagination_and_query_filters(self):
        self.client.force_authenticate(user=self.trabajador)

        # Sin ?page= mantiene compatibilidad de arreglo plano
        plain_resp = self.client.get('/api/animales/')
        self.assertEqual(plain_resp.status_code, status.HTTP_200_OK)
        self.assertIsInstance(plain_resp.data, list)
        self.assertEqual(len(plain_resp.data), 10)

        # Con ?page= retorna estructura paginada
        paged_resp = self.client.get('/api/animales/?page=1&page_size=4')
        self.assertEqual(paged_resp.status_code, status.HTTP_200_OK)
        self.assertIsInstance(paged_resp.data, dict)
        self.assertEqual(paged_resp.data['count'], 10)
        self.assertEqual(len(paged_resp.data['results']), 4)

        # Filtros por tipo_alerta, animal y fecha inválida -> 400
        filtered_alerts = self.client.get(
            f'/api/alertas/?tipo_alerta=TEMPERATURA&animal={self.animales[0].collar_id}'
        )
        self.assertEqual(filtered_alerts.status_code, status.HTTP_200_OK)
        self.assertEqual(len(filtered_alerts.data), 1)

        bad_date = self.client.get('/api/reportes/?desde=fecha-mala')
        self.assertEqual(bad_date.status_code, status.HTTP_400_BAD_REQUEST)


class DatabaseConstraintsAndModelIntegrityTests(TestCase):
    """Valida CheckConstraints, manejo de password unusable, createsuperuser y display_id."""

    def setUp(self):
        self.admin = create_admin()

    def test_telemetria_check_constraints_reject_out_of_range_values(self):
        animal = create_animal(collar_id='CHK-001', agregado_por=self.admin)
        invalid_cases = [
            ('lat_high', {'latitud': 90.1}),
            ('lat_low', {'latitud': -90.1}),
            ('lng_high', {'longitud': 180.1}),
            ('lng_low', {'longitud': -180.1}),
            ('temp_low', {'temperatura_corporal': 24.9}),
            ('temp_high', {'temperatura_corporal': 48.1}),
            ('bpm_low', {'frecuencia_cardiaca': 9}),
            ('bpm_high', {'frecuencia_cardiaca': 261}),
        ]
        for label, overrides in invalid_cases:
            with self.subTest(case=label):
                kwargs = {
                    'animal': animal,
                    'latitud': POINT_INSIDE[0],
                    'longitud': POINT_INSIDE[1],
                    'temperatura_corporal': 38.5,
                    'frecuencia_cardiaca': 75,
                }
                kwargs.update(overrides)
                with self.subTest(case=label), transaction.atomic(), self.assertRaises(IntegrityError):
                    Telemetria.objects.create(**kwargs)

    def test_animal_check_constraint_rejects_non_positive_peso_kg(self):
        for bad_weight in (0.0, -3.5):
            with self.subTest(peso_kg=bad_weight), transaction.atomic(), self.assertRaises(IntegrityError):
                Animal.objects.create(
                    collar_id=f'BAD-W-{bad_weight}',
                    tipo_animal='OVINO',
                    raza='Suffolk',
                    edad=2,
                    peso_kg=bad_weight,
                    sexo='H',
                    color='Blanco',
                    agregado_por=self.admin,
                )

    def test_user_set_unusable_password_preserved_on_save(self):
        user = User(
            username='unusable_user',
            email='unusable@camport.test',
            RUT='55555555-5',
            domicilio='Predio Test',
            sexo='O',
            fecha_nacimiento=date(1995, 6, 15),
        )
        user.set_unusable_password()
        user.save()
        user.refresh_from_db()
        self.assertFalse(user.has_usable_password())
        self.assertTrue(user.password.startswith('!'))

    def test_createsuperuser_works_cleanly(self):
        with patch.dict(os.environ, {'DJANGO_SUPERUSER_PASSWORD': 'SuperUserPass!2026'}):
            call_command(
                'createsuperuser',
                interactive=False,
                username='cli_superuser',
                email='cli_su@camport.test',
            )
        su = User.objects.get(username='cli_superuser')
        self.assertTrue(su.is_superuser)
        self.assertTrue(su.is_staff)
        self.assertTrue(su.check_password('SuperUserPass!2026'))

    def test_animal_display_id_orders_numerically_past_999(self):
        Animal.objects.create(
            collar_id='OVINO-N-999',
            display_id='OVINO-999',
            tipo_animal='OVINO',
            raza='Suffolk',
            edad=3,
            peso_kg=60.0,
            sexo='H',
            color='Blanco',
            agregado_por=self.admin,
        )
        animal_1000 = create_animal(collar_id='OVINO-N-1000', tipo_animal='OVINO', agregado_por=self.admin)
        self.assertEqual(animal_1000.display_id, 'OVINO-1000')

        animal_1001 = create_animal(collar_id='OVINO-N-1001', tipo_animal='OVINO', agregado_por=self.admin)
        self.assertEqual(animal_1001.display_id, 'OVINO-1001')


class AlertResolutionAndCSVExportTests(APITestCase):
    """Valida atomicidad/idempotencia al resolver alertas y seguridad/exactitud de CSV."""

    def setUp(self):
        self.admin = create_admin()
        self.trabajador = create_trabajador()
        self.geocerca = create_geocerca(creado_por=self.admin, activa=True)
        self.animal = create_animal(
            collar_id='CSV-001',
            tipo_animal='OVINO',
            geocerca=self.geocerca,
            agregado_por=self.admin,
        )

    def _parse_csv(self, response):
        raw = response.content.decode('utf-8-sig')
        reader = csv.reader(io.StringIO(raw), delimiter=';')
        return list(reader)

    def test_resolver_and_resolver_y_reportar_are_atomic_and_idempotent_preserving_mttr(self):
        self.client.force_authenticate(user=self.trabajador)
        alerta = create_alerta(animal=self.animal, usuarios=[self.trabajador])
        au = alerta.usuarios_notificados.get(usuario=self.trabajador)

        t0 = datetime(2026, 12, 14, 10, 0, 0, tzinfo=UTC)
        t1 = t0 + timedelta(hours=2)

        with patch('django.utils.timezone.now', return_value=t0):
            resp1 = self.client.post(f'/api/alertas/{alerta.id}/resolver/', {'observaciones': 'Primera'}, format='json')
        self.assertEqual(resp1.status_code, status.HTTP_200_OK)
        alerta.refresh_from_db()
        self.assertTrue(alerta.resuelta)
        self.assertEqual(alerta.fecha_resolucion, t0)

        # Doble resolución (por /resolver/ y por /resolver_y_reportar/) no debe fallar ni alterar MTTR
        with patch('django.utils.timezone.now', return_value=t1):
            resp2 = self.client.post(f'/api/alertas/{alerta.id}/resolver/', {'observaciones': 'Segunda'}, format='json')
            resp3 = self.client.post(
                f'/api/alertas-usuario/{au.id}/resolver_y_reportar/',
                {'observaciones': 'Tercera'},
                format='json',
            )

        self.assertEqual(resp2.status_code, status.HTTP_200_OK)
        self.assertEqual(resp3.status_code, status.HTTP_200_OK)
        alerta.refresh_from_db()
        self.assertEqual(alerta.fecha_resolucion, t0)
        self.assertEqual(Reporte.objects.filter(alerta=alerta).count(), 1)

    def test_csv_export_get_does_not_mutate_db_and_post_marks_exported(self):
        self.client.force_authenticate(user=self.trabajador)
        alerta = create_alerta(animal=self.animal, resuelta=True)
        reporte = create_reporte(alerta=alerta, generado_por=self.trabajador)

        get_resp = self.client.get('/api/reportes/exportar_csv/')
        self.assertEqual(get_resp.status_code, status.HTTP_200_OK)
        reporte.refresh_from_db()
        self.assertFalse(reporte.exportado)
        self.assertIsNone(reporte.fecha_exportacion)

        post_resp = self.client.post('/api/reportes/exportar_csv/')
        self.assertEqual(post_resp.status_code, status.HTTP_200_OK)
        reporte.refresh_from_db()
        self.assertTrue(reporte.exportado)
        self.assertIsNotNone(reporte.fecha_exportacion)

    def test_csv_export_neutralizes_formula_injection_and_preserves_zero(self):
        self.client.force_authenticate(user=self.trabajador)
        prefixes = ['=CMD()', '+SUM(1,2)', '-1+1', '@SUM(1,1)', '\t=1', '\r=1']
        for idx, payload in enumerate(prefixes):
            alerta = create_alerta(
                animal=self.animal,
                mensaje=payload,
                resuelta=True,
                valor_registrado=0.0 if idx == 0 else 41.2,
            )
            create_reporte(alerta=alerta, generado_por=self.trabajador, observaciones=payload)

        resp = self.client.post('/api/reportes/exportar_csv/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        rows = self._parse_csv(resp)
        headers = rows[0]
        data_rows = rows[1:]
        self.assertEqual(len(data_rows), len(prefixes))

        msg_idx = headers.index('Mensaje')
        obs_idx = headers.index('Observaciones')
        val_idx = headers.index('Valor Registrado')

        mensajes_exportados = {row[msg_idx] for row in data_rows}
        obs_exportadas = {row[obs_idx] for row in data_rows}
        for payload in prefixes:
            self.assertIn(f"'{payload}", mensajes_exportados)
            self.assertIn(f"'{payload}", obs_exportadas)

        # valor_registrado = 0.0 no se pierde como cadena vacía
        valores = [row[val_idx] for row in data_rows]
        self.assertIn('0.0', valores)

    def test_csv_export_filtrado_inclusive_end_date_and_invalid_date_400(self):
        self.client.force_authenticate(user=self.trabajador)
        alerta = create_alerta(animal=self.animal, resuelta=True)
        reporte = create_reporte(alerta=alerta, generado_por=self.trabajador, observaciones='Mismo día')
        target_dt = timezone.make_aware(datetime(2026, 12, 14, 16, 45, 0))
        Reporte.objects.filter(pk=reporte.pk).update(fecha_generacion=target_dt)

        resp = self.client.post(
            '/api/reportes/exportar_csv_filtrado/',
            {'fecha_desde': '2026-12-14', 'fecha_hasta': '2026-12-14'},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        rows = self._parse_csv(resp)
        self.assertEqual(len(rows), 2)

        bad_resp = self.client.post(
            '/api/reportes/exportar_csv_filtrado/',
            {'fecha_hasta': 'fecha-invalida'},
            format='json',
        )
        self.assertEqual(bad_resp.status_code, status.HTTP_400_BAD_REQUEST)


class AnalyticsEndpointTests(APITestCase):
    """Valida agregaciones SQL en un paso y MTTR en /api/reportes/estadisticas/."""

    def setUp(self):
        self.admin = create_admin()
        self.trabajador = create_trabajador()
        self.ovino = create_animal(collar_id='AN-OV-01', tipo_animal='OVINO', agregado_por=self.admin)
        self.bovino = create_animal(collar_id='AN-BV-01', tipo_animal='BOVINO', agregado_por=self.admin)

        t_base = timezone.make_aware(datetime(2026, 12, 14, 12, 0, 0))

        # Telemetría OVINO: temp [38.0, 40.0] -> avg 39.0; bpm [80, 100] -> avg 90.0
        for temp, bpm in ((38.0, 80), (40.0, 100)):
            tel = create_telemetria(animal=self.ovino, temperatura_corporal=temp, frecuencia_cardiaca=bpm)
            Telemetria.objects.filter(pk=tel.pk).update(timestamp=t_base)

        # Telemetría BOVINO: 1 lectura el día anterior (para validar filtro de fechas)
        tel_bov = create_telemetria(animal=self.bovino, temperatura_corporal=38.5, frecuencia_cardiaca=65)
        Telemetria.objects.filter(pk=tel_bov.pk).update(timestamp=t_base - timedelta(days=2))

        # 3 alertas: 2 resueltas (MTTR 120s y 240s -> promedio 180s), 1 activa
        a1 = create_alerta(animal=self.ovino, tipo_alerta='TEMPERATURA', resuelta=True, valor_registrado=41.0)
        Alerta.objects.filter(pk=a1.pk).update(
            timestamp=t_base,
            fecha_resolucion=t_base + timedelta(seconds=120),
        )
        a2 = create_alerta(animal=self.ovino, tipo_alerta='FRECUENCIA', resuelta=True, valor_registrado=130)
        Alerta.objects.filter(pk=a2.pk).update(
            timestamp=t_base,
            fecha_resolucion=t_base + timedelta(seconds=240),
        )
        a3 = create_alerta(animal=self.bovino, tipo_alerta='PERIMETRO', resuelta=False, valor_registrado=None)
        Alerta.objects.filter(pk=a3.pk).update(timestamp=t_base - timedelta(days=2))

    def test_estadisticas_requires_authentication(self):
        resp = self.client.get('/api/reportes/estadisticas/')
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_estadisticas_returns_single_pass_aggregations_and_mttr(self):
        self.client.force_authenticate(user=self.trabajador)
        with CaptureQueriesContext(connection) as ctx:
            resp = self.client.get('/api/reportes/estadisticas/')

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertLessEqual(len(ctx), 6)

        data = resp.data
        resumen = data['resumen_alertas']
        self.assertEqual(resumen['total'], 3)
        self.assertEqual(resumen['activas'], 1)
        self.assertEqual(resumen['resueltas'], 2)
        self.assertAlmostEqual(resumen['resolution_rate'], round(2 / 3, 4), places=4)
        self.assertAlmostEqual(resumen['mttr_seconds'], 180.0, places=2)

        por_tipo = {row['tipo_alerta']: row for row in data['por_tipo']}
        self.assertEqual(por_tipo['TEMPERATURA']['total'], 1)
        self.assertEqual(por_tipo['TEMPERATURA']['resueltas'], 1)
        self.assertEqual(por_tipo['PERIMETRO']['activas'], 1)

        por_animal = {row['collar_id']: row for row in data['por_animal']}
        self.assertEqual(por_animal['AN-OV-01']['total'], 2)
        self.assertEqual(por_animal['AN-BV-01']['total'], 1)

        especies = {row['especie']: row for row in data['telemetria_por_especie']}
        self.assertEqual(especies['OVINO']['reading_count'], 2)
        self.assertAlmostEqual(especies['OVINO']['avg_temp'], 39.0)
        self.assertAlmostEqual(especies['OVINO']['min_temp'], 38.0)
        self.assertAlmostEqual(especies['OVINO']['max_temp'], 40.0)
        self.assertAlmostEqual(especies['OVINO']['avg_bpm'], 90.0)
        self.assertEqual(especies['OVINO']['min_bpm'], 80)
        self.assertEqual(especies['OVINO']['max_bpm'], 100)
        self.assertEqual(especies['BOVINO']['reading_count'], 1)

    def test_estadisticas_date_filters_and_invalid_dates_400(self):
        self.client.force_authenticate(user=self.trabajador)

        resp = self.client.get('/api/reportes/estadisticas/?fecha_inicio=2026-12-14&fecha_fin=2026-12-14')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data['resumen_alertas']['total'], 2)
        self.assertEqual(resp.data['resumen_alertas']['activas'], 0)
        self.assertEqual(resp.data['resumen_alertas']['resueltas'], 2)
        especies = {row['especie']: row for row in resp.data['telemetria_por_especie']}
        self.assertIn('OVINO', especies)
        self.assertNotIn('BOVINO', especies)

        bad_resp = self.client.get('/api/reportes/estadisticas/?fecha_inicio=no-valida')
        self.assertEqual(bad_resp.status_code, status.HTTP_400_BAD_REQUEST)
        bad_end = self.client.get('/api/reportes/estadisticas/?fecha_fin=2026-02-31')
        self.assertEqual(bad_end.status_code, status.HTTP_400_BAD_REQUEST)
