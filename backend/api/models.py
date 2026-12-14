from django.contrib.auth.hashers import (
    identify_hasher,
    is_password_usable,
    make_password,
)
from django.contrib.auth.models import AbstractUser
from django.db import models, transaction


# 1. Modelo de Usuario Extendido
class User(AbstractUser):
    RUT = models.CharField(max_length=12, unique=True, null=True, blank=True)
    domicilio = models.CharField(max_length=255, blank=True, default='')
    SEXO_CHOICES = [('M', 'Masculino'), ('F', 'Femenino'), ('O', 'Otro')]
    sexo = models.CharField(max_length=1, choices=SEXO_CHOICES, blank=True, default='O')
    fecha_nacimiento = models.DateField(null=True, blank=True)

    def save(self, *args, **kwargs):
        if self.RUT is not None and not self.RUT.strip():
            self.RUT = None
        # Evita re-hashear contraseñas inutilizables (!) o hashes válidos de otros algoritmos
        if self.password and is_password_usable(self.password):
            try:
                identify_hasher(self.password)
            except ValueError:
                self.password = make_password(self.password)
        super().save(*args, **kwargs)


# 2. Modelo del Ganado (Animal)
class Animal(models.Model):
    TIPO_ANIMAL_CHOICES = [
        ('OVINO', 'Ovinos'),
        ('BOVINO', 'Bovinos'),
        ('EQUINO', 'Equinos'),
    ]
    SEXO_ANIMAL_CHOICES = [('M', 'Macho'), ('H', 'Hembra')]

    collar_id = models.CharField(max_length=50, unique=True, primary_key=True)
    display_id = models.CharField(max_length=50, unique=True, editable=False, blank=True)
    tipo_animal = models.CharField(max_length=10, choices=TIPO_ANIMAL_CHOICES)
    raza = models.CharField(max_length=100)
    edad = models.PositiveIntegerField()
    peso_kg = models.FloatField()
    sexo = models.CharField(max_length=1, choices=SEXO_ANIMAL_CHOICES)
    color = models.CharField(max_length=50)
    geocerca = models.ForeignKey('Geocerca', on_delete=models.SET_NULL, null=True, blank=True, related_name='animales')
    agregado_por = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='ganado_agregado')

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(peso_kg__gt=0.0),
                name='animal_peso_kg_gt_0',
            ),
        ]

    def save(self, *args, **kwargs):
        # Calcula el máximo numérico en lugar de orden alfabético para no colisionar tras 999
        if not self.display_id:
            with transaction.atomic():
                prefix = f'{self.tipo_animal}-'
                existing_ids = (
                    Animal.objects.select_for_update()
                    .filter(tipo_animal=self.tipo_animal, display_id__startswith=prefix)
                    .values_list('display_id', flat=True)
                )
                max_number = 0
                for did in existing_ids:
                    suffix = did[len(prefix):]
                    if suffix.isdigit():
                        max_number = max(max_number, int(suffix))
                self.display_id = f'{self.tipo_animal}-{max_number + 1:03d}'
                super().save(*args, **kwargs)
            return

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.tipo_animal} ({self.display_id or self.collar_id})"


# 3. Modelo de Datos de Telemetría
class Telemetria(models.Model):
    animal = models.ForeignKey(Animal, on_delete=models.CASCADE, related_name='telemetria')
    timestamp = models.DateTimeField(auto_now_add=True)
    latitud = models.FloatField()
    longitud = models.FloatField()
    temperatura_corporal = models.FloatField()
    frecuencia_cardiaca = models.PositiveIntegerField()

    class Meta:
        ordering = ['-timestamp']
        indexes = [
            models.Index(fields=['animal', '-timestamp']),
            models.Index(fields=['-timestamp']),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(latitud__gte=-90.0, latitud__lte=90.0),
                name='telemetria_latitud_range',
            ),
            models.CheckConstraint(
                condition=models.Q(longitud__gte=-180.0, longitud__lte=180.0),
                name='telemetria_longitud_range',
            ),
            models.CheckConstraint(
                condition=models.Q(temperatura_corporal__gte=25.0, temperatura_corporal__lte=48.0),
                name='telemetria_temp_range',
            ),
            models.CheckConstraint(
                condition=models.Q(frecuencia_cardiaca__gte=10, frecuencia_cardiaca__lte=260),
                name='telemetria_bpm_range',
            ),
        ]

    def __str__(self):
        return f"Telemetría de {self.animal.collar_id} a las {self.timestamp}"


# 4. Modelo de Geocerca
class Geocerca(models.Model):
    nombre = models.CharField(max_length=100, unique=True)
    coordenadas = models.JSONField()
    creado_por = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    activa = models.BooleanField(default=True)

    class Meta:
        indexes = [
            models.Index(fields=['activa']),
        ]

    def __str__(self):
        return self.nombre


# 5. Modelo de Alertas
class Alerta(models.Model):
    TIPO_ALERTA_CHOICES = [
        ('TEMPERATURA', 'Temperatura Anormal'),
        ('FRECUENCIA', 'Frecuencia Cardíaca Anormal'),
        ('PERIMETRO', 'Fuera de Perímetro'),
    ]

    animal = models.ForeignKey(Animal, on_delete=models.CASCADE, related_name='alertas')
    tipo_alerta = models.CharField(max_length=20, choices=TIPO_ALERTA_CHOICES)
    mensaje = models.TextField()
    timestamp = models.DateTimeField(auto_now_add=True)
    resuelta = models.BooleanField(default=False)
    fecha_resolucion = models.DateTimeField(null=True, blank=True)
    valor_registrado = models.FloatField(null=True, blank=True)  # Valor que disparó la alerta

    class Meta:
        ordering = ['-timestamp']
        indexes = [
            models.Index(fields=['resuelta', '-timestamp']),
            models.Index(fields=['animal', 'tipo_alerta', '-timestamp']),
        ]

    def __str__(self):
        return f"{self.tipo_alerta} - {self.animal.collar_id}"


# 6. Modelo de Alertas por Usuario
class AlertaUsuario(models.Model):
    alerta = models.ForeignKey(Alerta, on_delete=models.CASCADE, related_name='usuarios_notificados')
    usuario = models.ForeignKey(User, on_delete=models.CASCADE, related_name='alertas_recibidas')
    leido = models.BooleanField(default=False)
    fecha_lectura = models.DateTimeField(null=True, blank=True)
    eliminada = models.BooleanField(default=False)  # Para eliminar sin perder el registro

    class Meta:
        indexes = [
            models.Index(fields=['usuario', 'eliminada', 'leido']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['alerta', 'usuario'],
                name='unique_alerta_usuario',
            ),
        ]

    def __str__(self):
        return f"Alerta {self.alerta.id} para {self.usuario.username}"


# 7. Modelo de Reportes (Historial de Alertas Resueltas)
class Reporte(models.Model):
    alerta = models.OneToOneField(Alerta, on_delete=models.CASCADE, related_name='reporte')
    generado_por = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='reportes_generados')
    fecha_generacion = models.DateTimeField(auto_now_add=True)
    observaciones = models.TextField(blank=True, null=True)
    exportado = models.BooleanField(default=False)
    fecha_exportacion = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-fecha_generacion']
        indexes = [
            models.Index(fields=['-fecha_generacion']),
        ]

    def __str__(self):
        return f"Reporte {self.id} - {self.alerta.tipo_alerta}"
