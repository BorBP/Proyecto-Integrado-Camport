from datetime import date
from itertools import count

from django.contrib.auth.models import Permission

from api.models import (
    Alerta,
    AlertaUsuario,
    Animal,
    Geocerca,
    Reporte,
    Telemetria,
    User,
)

_seq = count(1)

DEFAULT_GEOCERCA_COORDS = [
    {'lat': -38.84233, 'lng': -72.29892},
    {'lat': -38.84733, 'lng': -72.29888},
    {'lat': -38.84746, 'lng': -72.29030},
    {'lat': -38.84148, 'lng': -72.29019},
]

POINT_INSIDE = (-38.8444, -72.2946)
POINT_OUTSIDE = (-38.8300, -72.2800)


def _next_id():
    return next(_seq)


def create_user(
    *,
    username=None,
    password='TestPass!234',
    is_staff=False,
    is_superuser=False,
    is_active=True,
    rut=None,
    **extra,
):
    idx = _next_id()
    username = username or f'user_{idx}'
    rut = rut or f'{10000000 + idx}-{idx % 10}'
    user = User(
        username=username,
        email=extra.pop('email', f'{username}@camport.test'),
        RUT=rut,
        domicilio=extra.pop('domicilio', f'Predio {idx}'),
        sexo=extra.pop('sexo', 'M'),
        fecha_nacimiento=extra.pop('fecha_nacimiento', date(1990, 1, 1)),
        is_staff=is_staff,
        is_superuser=is_superuser,
        is_active=is_active,
        **extra,
    )
    user.set_password(password)
    user.save()
    return user


def create_admin(**kwargs):
    kwargs.setdefault('is_staff', True)
    kwargs.setdefault('is_superuser', True)
    kwargs.setdefault('username', f'admin_{_next_id()}')
    return create_user(**kwargs)


def create_trabajador(**kwargs):
    kwargs.setdefault('is_staff', False)
    kwargs.setdefault('is_superuser', False)
    kwargs.setdefault('username', f'trabajador_{_next_id()}')
    return create_user(**kwargs)


def create_simulator_user(**kwargs):
    kwargs.setdefault('is_staff', False)
    kwargs.setdefault('is_superuser', False)
    kwargs.setdefault('username', f'simulator_{_next_id()}')
    user = create_user(**kwargs)
    perm = Permission.objects.get(
        content_type__app_label='api',
        codename='add_telemetria',
    )
    user.user_permissions.set([perm])
    return user


def create_geocerca(*, nombre=None, coordenadas=None, creado_por=None, activa=True):
    idx = _next_id()
    return Geocerca.objects.create(
        nombre=nombre or f'Geocerca {idx}',
        coordenadas=coordenadas if coordenadas is not None else list(DEFAULT_GEOCERCA_COORDS),
        creado_por=creado_por,
        activa=activa,
    )


def create_animal(
    *,
    collar_id=None,
    tipo_animal='OVINO',
    raza='Suffolk',
    edad=3,
    peso_kg=65.0,
    sexo='H',
    color='Blanco',
    geocerca=None,
    agregado_por=None,
):
    idx = _next_id()
    return Animal.objects.create(
        collar_id=collar_id or f'COLLAR-{idx:04d}',
        tipo_animal=tipo_animal,
        raza=raza,
        edad=edad,
        peso_kg=peso_kg,
        sexo=sexo,
        color=color,
        geocerca=geocerca,
        agregado_por=agregado_por,
    )


def create_telemetria(
    *,
    animal,
    latitud=POINT_INSIDE[0],
    longitud=POINT_INSIDE[1],
    temperatura_corporal=38.8,
    frecuencia_cardiaca=80,
):
    return Telemetria.objects.create(
        animal=animal,
        latitud=latitud,
        longitud=longitud,
        temperatura_corporal=temperatura_corporal,
        frecuencia_cardiaca=frecuencia_cardiaca,
    )


def create_alerta(
    *,
    animal,
    tipo_alerta='TEMPERATURA',
    mensaje='Fiebre detectada: 41.0°C',
    resuelta=False,
    valor_registrado=41.0,
    usuarios=None,
):
    alerta = Alerta.objects.create(
        animal=animal,
        tipo_alerta=tipo_alerta,
        mensaje=mensaje,
        resuelta=resuelta,
        valor_registrado=valor_registrado,
    )
    if usuarios:
        AlertaUsuario.objects.bulk_create(
            [AlertaUsuario(alerta=alerta, usuario=usuario) for usuario in usuarios]
        )
    return alerta


def create_reporte(*, alerta, generado_por=None, observaciones='', exportado=False):
    return Reporte.objects.create(
        alerta=alerta,
        generado_por=generado_por,
        observaciones=observaciones,
        exportado=exportado,
    )
