from channels.db import database_sync_to_async
from channels.middleware import BaseMiddleware
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import AccessToken

User = get_user_model()


def _extract_bearer_token(scope):
    """Extrae el JWT desde subprotocolos ['bearer', token] sin exponerlo en la URL."""
    subprotocols = scope.get('subprotocols') or []
    for idx, proto in enumerate(subprotocols):
        if isinstance(proto, str) and proto.lower() == 'bearer' and idx + 1 < len(subprotocols):
            candidate = subprotocols[idx + 1]
            if isinstance(candidate, str) and candidate.strip():
                return candidate.strip()
    return None


@database_sync_to_async
def _get_active_user(user_id):
    return User.objects.filter(pk=user_id, is_active=True).first()


class JWTAuthMiddleware(BaseMiddleware):
    """Autentica conexiones WebSocket validando un AccessToken JWT en subprotocols."""

    async def __call__(self, scope, receive, send):
        scope = dict(scope)
        scope['user'] = AnonymousUser()
        scope['token_exp'] = None

        raw_token = _extract_bearer_token(scope)
        if raw_token:
            try:
                validated_token = AccessToken(raw_token)
                user_id = validated_token.get(api_settings.USER_ID_CLAIM)
                exp = validated_token.get('exp')
                if user_id is not None:
                    user = await _get_active_user(user_id)
                    if user is not None:
                        scope['user'] = user
                        scope['token_exp'] = exp
            except (TokenError, InvalidToken, ValueError, KeyError, TypeError):
                # Token inválido o vencido: permanece AnonymousUser para cierre en connect()
                pass

        return await super().__call__(scope, receive, send)
