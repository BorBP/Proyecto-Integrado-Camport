from asgiref.sync import async_to_sync
from django.test import TestCase

from api.consumers import TelemetriaConsumer
from api.models import Alerta, AlertaUsuario
from api.tests.factories import (
    POINT_INSIDE,
    POINT_OUTSIDE,
    create_admin,
    create_animal,
    create_geocerca,
    create_trabajador,
)


class AlertasThresholdCharacterizationTests(TestCase):
    """Tests de caracterización para los umbrales R10 y cooldown R11."""

    def setUp(self):
        self.admin = create_admin()
        self.trabajador = create_trabajador()
        self.geocerca_activa = create_geocerca(creado_por=self.admin, activa=True)
        self.geocerca_inactiva = create_geocerca(creado_por=self.admin, activa=False)
        self.consumer = TelemetriaConsumer()

    def _run_check(self, animal, *, lat=POINT_INSIDE[0], lng=POINT_INSIDE[1], temp=38.8, bpm=80):
        payload = {
            'collar_id': animal.collar_id,
            'latitud': lat,
            'longitud': lng,
            'temperatura_corporal': temp,
            'frecuencia_cardiaca': bpm,
        }
        return async_to_sync(self.consumer.check_alerts)(payload)

    def test_temperatura_limite_superior_40_0_no_alerta_vs_40_1_fiebre(self):
        animal_ok = create_animal(geocerca=self.geocerca_activa, agregado_por=self.admin)
        alertas_ok = self._run_check(animal_ok, temp=40.0)
        self.assertEqual(alertas_ok, [])
        self.assertEqual(Alerta.objects.filter(animal=animal_ok).count(), 0)

        animal_fiebre = create_animal(geocerca=self.geocerca_activa, agregado_por=self.admin)
        alertas_fiebre = self._run_check(animal_fiebre, temp=40.1)
        self.assertEqual(len(alertas_fiebre), 1)
        self.assertEqual(alertas_fiebre[0]['tipo'], 'TEMPERATURA')
        self.assertEqual(alertas_fiebre[0]['subtipo'], 'FIEBRE')
        self.assertEqual(Alerta.objects.filter(animal=animal_fiebre, tipo_alerta='TEMPERATURA').count(), 1)
        self.assertGreaterEqual(AlertaUsuario.objects.filter(alerta__animal=animal_fiebre).count(), 2)

    def test_temperatura_limite_inferior_37_5_no_alerta_vs_37_4_hipotermia(self):
        animal_ok = create_animal(geocerca=self.geocerca_activa, agregado_por=self.admin)
        self.assertEqual(self._run_check(animal_ok, temp=37.5), [])

        animal_hipo = create_animal(geocerca=self.geocerca_activa, agregado_por=self.admin)
        alertas = self._run_check(animal_hipo, temp=37.4)
        self.assertEqual(len(alertas), 1)
        self.assertEqual(alertas[0]['tipo'], 'TEMPERATURA')
        self.assertEqual(alertas[0]['subtipo'], 'HIPOTERMIA')

    def test_frecuencia_limite_superior_120_no_alerta_vs_121_agitacion(self):
        animal_ok = create_animal(geocerca=self.geocerca_activa, agregado_por=self.admin)
        self.assertEqual(self._run_check(animal_ok, bpm=120), [])

        animal_alta = create_animal(geocerca=self.geocerca_activa, agregado_por=self.admin)
        alertas = self._run_check(animal_alta, bpm=121)
        self.assertEqual(len(alertas), 1)
        self.assertEqual(alertas[0]['tipo'], 'FRECUENCIA')
        self.assertEqual(alertas[0]['subtipo'], 'AGITACION')

    def test_frecuencia_limite_inferior_40_no_alerta_vs_39_bajo_estimulo(self):
        animal_ok = create_animal(geocerca=self.geocerca_activa, agregado_por=self.admin)
        self.assertEqual(self._run_check(animal_ok, bpm=40), [])

        animal_baja = create_animal(geocerca=self.geocerca_activa, agregado_por=self.admin)
        alertas = self._run_check(animal_baja, bpm=39)
        self.assertEqual(len(alertas), 1)
        self.assertEqual(alertas[0]['tipo'], 'FRECUENCIA')
        self.assertEqual(alertas[0]['subtipo'], 'BAJO_ESTIMULO')

    def test_perimetro_dentro_no_alerta_vs_fuera_de_geocerca_activa(self):
        animal_dentro = create_animal(geocerca=self.geocerca_activa, agregado_por=self.admin)
        self.assertEqual(
            self._run_check(animal_dentro, lat=POINT_INSIDE[0], lng=POINT_INSIDE[1]),
            [],
        )

        animal_fuera = create_animal(geocerca=self.geocerca_activa, agregado_por=self.admin)
        alertas = self._run_check(animal_fuera, lat=POINT_OUTSIDE[0], lng=POINT_OUTSIDE[1])
        self.assertEqual(len(alertas), 1)
        self.assertEqual(alertas[0]['tipo'], 'PERIMETRO')
        self.assertEqual(alertas[0]['subtipo'], 'FUGA')
        self.assertEqual(Alerta.objects.filter(animal=animal_fuera, tipo_alerta='PERIMETRO').count(), 1)

    def test_fuera_de_geocerca_inactiva_no_genera_alerta_perimetro(self):
        animal = create_animal(geocerca=self.geocerca_inactiva, agregado_por=self.admin)
        alertas = self._run_check(animal, lat=POINT_OUTSIDE[0], lng=POINT_OUTSIDE[1])
        self.assertEqual(alertas, [])
        self.assertEqual(Alerta.objects.filter(animal=animal).count(), 0)

    def test_cooldown_impide_duplicar_alerta_en_ventana_activa(self):
        animal = create_animal(geocerca=self.geocerca_activa, agregado_por=self.admin)
        primera = self._run_check(animal, temp=41.2)
        segunda = self._run_check(animal, temp=41.5)

        self.assertEqual(len(primera), 1)
        self.assertEqual(segunda, [])
        self.assertEqual(Alerta.objects.filter(animal=animal, tipo_alerta='TEMPERATURA').count(), 1)


class AlertServiceUnitTests(TestCase):
    """Tests unitarios puros para servicio de alertas, cooldown determinístico y usuarios."""

    def setUp(self):
        self.admin = create_admin()
        self.trabajador = create_trabajador()
        self.geocerca_activa = create_geocerca(creado_por=self.admin, activa=True)
        self.geocerca_inactiva = create_geocerca(creado_por=self.admin, activa=False)

    def test_evaluar_telemetria_es_pura_y_evalua_umbrales_r10(self):
        from api.services.alertas import evaluar_telemetria

        base = {
            'collar_id': 'PURE-01',
            'latitud': POINT_INSIDE[0],
            'longitud': POINT_INSIDE[1],
            'temperatura_corporal': 38.8,
            'frecuencia_cardiaca': 80,
        }
        self.assertEqual(evaluar_telemetria(base, None), [])
        self.assertEqual(evaluar_telemetria(base, self.geocerca_activa), [])

        anomala = {
            'collar_id': 'PURE-01',
            'latitud': POINT_OUTSIDE[0],
            'longitud': POINT_OUTSIDE[1],
            'temperatura_corporal': 40.5,
            'frecuencia_cardiaca': 125,
        }
        candidatas = evaluar_telemetria(anomala, self.geocerca_activa)
        subtipos = {c.subtipo for c in candidatas}
        self.assertEqual(subtipos, {'FIEBRE', 'AGITACION', 'FUGA'})

        candidatas_inactiva = evaluar_telemetria(anomala, self.geocerca_inactiva)
        self.assertEqual({c.subtipo for c in candidatas_inactiva}, {'FIEBRE', 'AGITACION'})

    def test_cooldown_tracker_deterministico_con_reloj_inyectado(self):
        from api.services.alertas import AlertCooldownTracker

        now_value = 1000.0
        tracker = AlertCooldownTracker(cleanup_interval=60, max_cooldown=40, clock=lambda: now_value)

        self.assertTrue(tracker.can_send_alert('C-1', 'temp', 40))
        self.assertFalse(tracker.can_send_alert('C-1', 'temp', 40))

        now_value = 1039.9
        self.assertFalse(tracker.can_send_alert('C-1', 'temp', 40))

        now_value = 1040.0
        self.assertTrue(tracker.can_send_alert('C-1', 'temp', 40))

        # Avanza más allá de cleanup_interval + 2*max_cooldown para probar purga
        now_value = 1200.0
        self.assertTrue(tracker.can_send_alert('C-2', 'bpm', 40))

    def test_procesar_alertas_excluye_cuentas_servicio_e_inactivos(self):
        from api.services.alertas import AlertCooldownTracker, procesar_alertas
        from api.tests.factories import create_simulator_user

        simulator_user = create_simulator_user()
        inactivo = create_trabajador(is_active=False)
        animal = create_animal(
            collar_id='SVC-ALERT-01',
            geocerca=self.geocerca_activa,
            agregado_por=self.admin,
        )
        tracker = AlertCooldownTracker(clock=lambda: 2000.0)
        payload = {
            'collar_id': animal.collar_id,
            'latitud': POINT_INSIDE[0],
            'longitud': POINT_INSIDE[1],
            'temperatura_corporal': 41.2,
            'frecuencia_cardiaca': 80,
        }
        generadas = procesar_alertas(payload, cooldown_tracker=tracker)
        self.assertEqual(len(generadas), 1)

        notificados_ids = set(
            AlertaUsuario.objects.filter(alerta__animal=animal).values_list('usuario_id', flat=True)
        )
        self.assertIn(self.admin.id, notificados_ids)
        self.assertIn(self.trabajador.id, notificados_ids)
        self.assertNotIn(simulator_user.id, notificados_ids)
        self.assertNotIn(inactivo.id, notificados_ids)

    def test_simulador_alcanza_umbrales_r10(self):
        from api.management.commands.simulate_collars import VitalSignsManager

        mgr = VitalSignsManager()
        for especie in ('OVINO', 'BOVINO', 'EQUINO'):
            collar_id = f'SIM-{especie}'
            mgr.initialize_animal(collar_id, especie)
            # Empujar repetidamente hacia el techo y piso para verificar límites alcanzables
            mgr.vital_signs[collar_id]['bpm'] = 140
            bpm_high = mgr.update_bpm(collar_id, max_variation=0, allow_anomalies=False)
            self.assertGreater(bpm_high, 120, f'{especie} debe poder superar 120 BPM')

            mgr.vital_signs[collar_id]['bpm'] = 33
            bpm_low = mgr.update_bpm(collar_id, max_variation=0, allow_anomalies=False)
            self.assertLess(bpm_low, 40, f'{especie} debe poder bajar de 40 BPM')

            mgr.vital_signs[collar_id]['temperatura'] = 40.4
            temp_high = mgr.update_temperature(collar_id, max_variation=0, allow_anomalies=False)
            self.assertGreater(temp_high, 40.0, f'{especie} debe poder superar 40.0°C')
