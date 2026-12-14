import math

from rest_framework import serializers

from .models import Alerta, AlertaUsuario, Animal, Geocerca, Reporte, Telemetria, User


def _validate_finite(value):
    if not math.isfinite(value):
        raise serializers.ValidationError('El valor debe ser un número finito.')
    return value


class TelemetriaInputSerializer(serializers.Serializer):
    """Valida la telemetría entrante por WebSocket dentro de rangos físicos (R05)."""

    collar_id = serializers.CharField(max_length=50)
    latitud = serializers.FloatField(min_value=-90.0, max_value=90.0)
    longitud = serializers.FloatField(min_value=-180.0, max_value=180.0)
    temperatura_corporal = serializers.FloatField(min_value=25.0, max_value=48.0)
    frecuencia_cardiaca = serializers.IntegerField(min_value=10, max_value=260)

    def validate_latitud(self, value):
        return _validate_finite(value)

    def validate_longitud(self, value):
        return _validate_finite(value)

    def validate_temperatura_corporal(self, value):
        return _validate_finite(value)

    def validate_frecuencia_cardiaca(self, value):
        if isinstance(value, bool):
            raise serializers.ValidationError('Frecuencia cardíaca inválida.')
        return value

    def validate_collar_id(self, value):
        if not Animal.objects.filter(collar_id=value).exists():
            raise serializers.ValidationError('Collar no registrado.')
        return value


class UserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False)

    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 'RUT',
                  'domicilio', 'sexo', 'fecha_nacimiento', 'is_staff', 'password']
        extra_kwargs = {'password': {'write_only': True}}

    def create(self, validated_data):
        password = validated_data.pop('password', None)
        user = User(**validated_data)
        if password:
            user.set_password(password)
        user.save()
        return user

    def update(self, instance, validated_data):
        password = validated_data.pop('password', None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        if password:
            instance.set_password(password)
        instance.save()
        return instance

class AnimalSerializer(serializers.ModelSerializer):
    agregado_por_username = serializers.CharField(source='agregado_por.username', read_only=True)
    geocerca_nombre = serializers.CharField(source='geocerca.nombre', read_only=True)
    # Campos de telemetría más reciente
    latitud = serializers.SerializerMethodField()
    longitud = serializers.SerializerMethodField()
    temperatura_corporal = serializers.SerializerMethodField()
    frecuencia_cardiaca = serializers.SerializerMethodField()

    class Meta:
        model = Animal
        fields = ['collar_id', 'display_id', 'tipo_animal', 'raza', 'edad', 'peso_kg',
                  'sexo', 'color', 'geocerca', 'geocerca_nombre', 'agregado_por', 'agregado_por_username',
                  'latitud', 'longitud', 'temperatura_corporal', 'frecuencia_cardiaca']
        read_only_fields = ['agregado_por', 'display_id', 'latitud', 'longitud',
                           'temperatura_corporal', 'frecuencia_cardiaca']

    def validate_peso_kg(self, value):
        if value <= 0:
            raise serializers.ValidationError('El peso debe ser mayor a 0 kg.')
        return value

    def _get_latest_field(self, obj, annotated_attr, model_attr):
        if hasattr(obj, annotated_attr):
            return getattr(obj, annotated_attr)
        # Fallback cuando se serializa una instancia fuera del queryset anotado (ej. POST)
        if not hasattr(obj, '_cached_ultima_telemetria'):
            obj._cached_ultima_telemetria = obj.telemetria.order_by('-timestamp', '-id').first()
        ultima = obj._cached_ultima_telemetria
        return getattr(ultima, model_attr) if ultima else None

    def get_latitud(self, obj):
        return self._get_latest_field(obj, 'latest_latitud', 'latitud')

    def get_longitud(self, obj):
        return self._get_latest_field(obj, 'latest_longitud', 'longitud')

    def get_temperatura_corporal(self, obj):
        return self._get_latest_field(obj, 'latest_temperatura_corporal', 'temperatura_corporal')

    def get_frecuencia_cardiaca(self, obj):
        return self._get_latest_field(obj, 'latest_frecuencia_cardiaca', 'frecuencia_cardiaca')

class TelemetriaSerializer(serializers.ModelSerializer):
    animal_tipo = serializers.CharField(source='animal.tipo_animal', read_only=True)
    latitud = serializers.FloatField(min_value=-90.0, max_value=90.0)
    longitud = serializers.FloatField(min_value=-180.0, max_value=180.0)
    temperatura_corporal = serializers.FloatField(min_value=25.0, max_value=48.0)
    frecuencia_cardiaca = serializers.IntegerField(min_value=10, max_value=260)

    class Meta:
        model = Telemetria
        fields = ['id', 'animal', 'animal_tipo', 'timestamp', 'latitud',
                  'longitud', 'temperatura_corporal', 'frecuencia_cardiaca']
        read_only_fields = ['timestamp']

class GeocercaSerializer(serializers.ModelSerializer):
    creado_por_username = serializers.CharField(source='creado_por.username', read_only=True)
    animales_count = serializers.SerializerMethodField()

    class Meta:
        model = Geocerca
        fields = ['id', 'nombre', 'coordenadas', 'creado_por',
                  'creado_por_username', 'fecha_creacion', 'activa', 'animales_count']
        read_only_fields = ['creado_por', 'fecha_creacion']

    def get_animales_count(self, obj):
        if hasattr(obj, '_animales_count'):
            return obj._animales_count
        return obj.animales.count()

class AlertaSerializer(serializers.ModelSerializer):
    animal_collar = serializers.CharField(source='animal.collar_id', read_only=True)
    animal_display_id = serializers.CharField(source='animal.display_id', read_only=True)
    animal_tipo = serializers.CharField(source='animal.tipo_animal', read_only=True)

    class Meta:
        model = Alerta
        fields = ['id', 'animal', 'animal_collar', 'animal_display_id', 'animal_tipo',
                  'tipo_alerta', 'mensaje', 'timestamp', 'resuelta', 'fecha_resolucion', 'valor_registrado']
        read_only_fields = ['timestamp']

class AlertaUsuarioSerializer(serializers.ModelSerializer):
    alerta_detalle = AlertaSerializer(source='alerta', read_only=True)
    usuario_username = serializers.CharField(source='usuario.username', read_only=True)

    class Meta:
        model = AlertaUsuario
        fields = ['id', 'alerta', 'alerta_detalle', 'usuario',
                  'usuario_username', 'leido', 'fecha_lectura', 'eliminada']
        read_only_fields = ['usuario', 'fecha_lectura']

class ReporteSerializer(serializers.ModelSerializer):
    alerta_detalle = AlertaSerializer(source='alerta', read_only=True)
    generado_por_username = serializers.CharField(source='generado_por.username', read_only=True)

    class Meta:
        model = Reporte
        fields = ['id', 'alerta', 'alerta_detalle', 'generado_por', 'generado_por_username',
                  'fecha_generacion', 'observaciones', 'exportado', 'fecha_exportacion']
        read_only_fields = ['fecha_generacion', 'generado_por']
