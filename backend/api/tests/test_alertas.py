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
