from datetime import date
import os
import secrets

from django.contrib.auth.models import Permission
from django.core.management.base import BaseCommand

from api.models import User


def ensure_simulator_account(username=None, password=None):
    """Crea o actualiza la cuenta de servicio con privilegio mínimo (api.add_telemetria)."""
    username = (username or os.environ.get('SIMULATOR_USERNAME') or 'simulator').strip()
    env_password = (
        password
        or os.environ.get('SIMULATOR_PASSWORD')
        or os.environ.get('SEED_SIMULATOR_PASSWORD')
        or ''
    ).strip()

    user = User.objects.filter(username=username).first()
    created = user is None
    generated_password = None

    if created:
        final_password = env_password or secrets.token_urlsafe(16)
        if not env_password:
            generated_password = final_password
        user = User(
            username=username,
            email=f'{username}@camport.local',
            RUT='11111111-1',
            domicilio='Servicio automatizado de telemetría',
            sexo='O',
            fecha_nacimiento=date(2000, 1, 1),
            is_staff=False,
            is_superuser=False,
            is_active=True,
        )
        user.set_password(final_password)
        user.save()
    else:
        # Garantiza privilegio mínimo aunque la cuenta haya existido antes
        user.is_staff = False
        user.is_superuser = False
        user.is_active = True
        if env_password:
            user.set_password(env_password)
        user.save()

    add_telemetria_perm = Permission.objects.get(
        content_type__app_label='api',
        codename='add_telemetria',
    )
    user.user_permissions.set([add_telemetria_perm])
    return user, generated_password, created


class Command(BaseCommand):
    help = 'Crea o actualiza la cuenta de servicio del simulador con permiso api.add_telemetria.'

    def add_arguments(self, parser):
        parser.add_argument('--username', type=str, default=None)
        parser.add_argument('--password', type=str, default=None)

    def handle(self, *args, **options):
        user, generated_password, created = ensure_simulator_account(
            username=options['username'],
            password=options['password'],
        )
        estado = 'creada' if created else 'actualizada'
        self.stdout.write(self.style.SUCCESS(f'Cuenta de servicio "{user.username}" {estado} (permiso: api.add_telemetria).'))
        if generated_password:
            self.stdout.write(
                f'Contraseña generada (se muestra una sola vez): {generated_password}'
            )
