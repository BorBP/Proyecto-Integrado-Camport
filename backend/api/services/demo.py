"""Cuentas de la demo pública. Solo se usan con DEMO_MODE=True."""

from api.models import User

ROLES_DEMO = {
    'administrador': ('admin', True),
    'trabajador': ('trabajador', False),
}


def obtener_usuario_demo(rol):
    """Devuelve la cuenta del rol y la repara si un visitante la borró o cambió."""
    if not isinstance(rol, str) or rol not in ROLES_DEMO:
        return None

    username, is_staff = ROLES_DEMO[rol]
    user = User.objects.filter(username=username).first() or User(username=username)
    user.is_active = True
    user.is_staff = is_staff
    # Sin superusuario ni contraseña utilizable: la demo solo entra por este camino
    user.is_superuser = False
    user.set_unusable_password()
    user.save()
    return user
