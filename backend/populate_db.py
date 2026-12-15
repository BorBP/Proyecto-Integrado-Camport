import os
import random
import secrets
from datetime import date

import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'ganadoproject.settings')
django.setup()

from api.management.commands.ensure_simulator_user import ensure_simulator_account  # noqa: E402
from api.models import Animal, Geocerca, Telemetria, User  # noqa: E402
from django.conf import settings  # noqa: E402


def _resolve_password(env_var):
    """Obtiene una contraseña desde el entorno o genera una aleatoria para desarrollo."""
    value = os.environ.get(env_var, '').strip()
    if value:
        return value, False
    return secrets.token_urlsafe(16), True


def create_users():
    """Crea usuarios iniciales de desarrollo sin contraseñas fijas en el código."""
    generated = []

    if not User.objects.filter(username='admin').exists():
        password, was_generated = _resolve_password('SEED_ADMIN_PASSWORD')
        admin = User(
            username='admin',
            email='admin@camport.local',
            RUT='12345678-9',
            domicilio='Calle Principal 123',
            sexo='M',
            fecha_nacimiento=date(1985, 5, 15),
            is_staff=True,
            is_superuser=True,
        )
        admin.set_password(password)
        admin.save()
        print('✓ Usuario admin creado')
        if was_generated:
            generated.append(('admin', password))

    if not User.objects.filter(username='trabajador').exists():
        password, was_generated = _resolve_password('SEED_TRABAJADOR_PASSWORD')
        trabajador = User(
            username='trabajador',
            email='trabajador@camport.local',
            RUT='98765432-1',
            domicilio='Calle Secundaria 456',
            sexo='F',
            fecha_nacimiento=date(1990, 8, 20),
            is_staff=False,
        )
        trabajador.set_password(password)
        trabajador.save()
        print('✓ Usuario trabajador creado')
        if was_generated:
            generated.append(('trabajador', password))

    simulator_user, sim_generated_password, sim_created = ensure_simulator_account()
    accion = 'creada' if sim_created else 'verificada'
    print(f'✓ Cuenta de servicio {simulator_user.username} {accion} (solo api.add_telemetria)')
    if sim_generated_password:
        generated.append((simulator_user.username, sim_generated_password))

    return generated


def create_geocerca():
    admin = User.objects.get(username='admin')
    # Geocerca en la Región de La Araucanía, Chile
    geocerca, _ = Geocerca.objects.update_or_create(
        nombre='Perímetro Principal',
        defaults={
            'coordenadas': [
                {'lat': -38.84233, 'lng': -72.29892},
                {'lat': -38.84733, 'lng': -72.29888},
                {'lat': -38.84746, 'lng': -72.29030},
                {'lat': -38.84148, 'lng': -72.29019},
            ],
            'creado_por': admin,
            'activa': True,
        },
    )
    print('✓ Geocerca "Perímetro Principal" lista')
    return geocerca


def create_animals(geocerca):
    admin = User.objects.get(username='admin')

    animales_data = [
        {'collar_id': 'OVINO-001', 'tipo_animal': 'OVINO', 'raza': 'Suffolk', 'edad': 2, 'peso_kg': 65.5, 'sexo': 'H', 'color': 'Blanco'},
        {'collar_id': 'OVINO-002', 'tipo_animal': 'OVINO', 'raza': 'Merino', 'edad': 3, 'peso_kg': 70.2, 'sexo': 'M', 'color': 'Blanco'},
        {'collar_id': 'BOVINO-001', 'tipo_animal': 'BOVINO', 'raza': 'Angus', 'edad': 4, 'peso_kg': 450.0, 'sexo': 'H', 'color': 'Negro'},
        {'collar_id': 'BOVINO-002', 'tipo_animal': 'BOVINO', 'raza': 'Hereford', 'edad': 3, 'peso_kg': 420.5, 'sexo': 'M', 'color': 'Marrón'},
        {'collar_id': 'EQUINO-001', 'tipo_animal': 'EQUINO', 'raza': 'Criollo', 'edad': 5, 'peso_kg': 380.0, 'sexo': 'M', 'color': 'Café'},
    ]

    centro_lat = -38.8444
    centro_lng = -72.2946

    for animal_data in animales_data:
        animal = Animal.objects.filter(collar_id=animal_data['collar_id']).first()
        if animal is None:
            # Asigna geocerca desde el inicio para que el simulador y las alertas operen (T007)
            animal = Animal.objects.create(**animal_data, geocerca=geocerca, agregado_por=admin)
            print(f'✓ Animal {animal.collar_id} creado con geocerca asignada')

            for _ in range(5):
                Telemetria.objects.create(
                    animal=animal,
                    latitud=centro_lat + random.uniform(-0.002, 0.002),
                    longitud=centro_lng + random.uniform(-0.003, 0.003),
                    temperatura_corporal=round(random.uniform(38.0, 39.5), 2),
                    frecuencia_cardiaca=random.randint(60, 100),
                )
            print(f'✓ Telemetría inicial creada para {animal.collar_id}')
        elif animal.geocerca is None:
            animal.geocerca = geocerca
            animal.save(update_fields=['geocerca'])
            print(f'✓ Geocerca asignada a {animal.collar_id}')


def main():
    # Evita cargar datos ficticios o generar cuentas demo fuera de desarrollo (T016)
    if not (settings.DEBUG or settings.DEMO_MODE):
        raise RuntimeError('populate_db solo se puede ejecutar con DEBUG=True o DEMO_MODE=True')

    print('Poblando base de datos de desarrollo...')
    generated_credentials = create_users()
    geocerca = create_geocerca()
    create_animals(geocerca)
    print('\n✅ Base de datos poblada exitosamente.')

    if generated_credentials:
        print('\nCredenciales generadas automáticamente (se muestran una sola vez):')
        for username, password in generated_credentials:
            print(f'  - {username}: {password}')


if __name__ == '__main__':
    main()
