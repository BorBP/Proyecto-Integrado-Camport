from rest_framework.permissions import SAFE_METHODS, BasePermission


class IsAdminOrReadOnly(BasePermission):
    """Permite lectura a usuarios autenticados y escritura solo a administradores."""

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return bool(user.is_staff)


class CanCreateTelemetria(BasePermission):
    """Permite lectura a autenticados y creación solo a administradores o cuentas de ingesta."""

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return bool(user.is_staff or user.has_perm('api.add_telemetria'))
