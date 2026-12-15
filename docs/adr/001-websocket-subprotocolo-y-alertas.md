# ADR 001: Autenticación WebSocket por subprotocolo y motor de alertas

- **Estado:** Aceptado
- **Contexto:** CAMPORT ingesta telemetría de collares simulados y transmite alertas en tiempo real hacia paneles React en navegador. La API WebSocket nativa de los navegadores no permite adjuntar cabeceras `Authorization` arbitrarias en el handshake, y enviar JWT por query string (`?token=...`) filtra credenciales en logs de acceso, historial y proxies intermedios.

## Decisión

1. **Subprotocolo WebSocket `['bearer', token]` sin eco del secreto:**
   - El cliente abre el socket con `['bearer', jwt]` en `Sec-WebSocket-Protocol`.
   - `AllowedHostsOriginValidator` filtra el origen HTTP y `JWTAuthMiddleware` valida el `AccessToken` de SimpleJWT contra usuarios activos (`is_active=True`), cargando `token_exp` en el `scope`.
   - `TelemetriaConsumer.connect()` acepta respondiendo únicamente `subprotocol='bearer'` (nunca devuelve el token en el handshake) y `receive()` cierra con código `4001` apenas `time.time() >= token_exp`.

2. **Servicio puro de alertas y resolución idempotente:**
   - La evaluación de umbrales fisiológicos (`temperatura_corporal` y `frecuencia_cardiaca`) y geométricos (polígonos Shapely 2D) vive en la función pura `evaluar_telemetria` dentro de `backend/api/services/alertas.py`, separada del transporte ASGI.
   - El anti-spam se gestiona en `AlertCooldownTracker` con `threading.Lock` y reloj inyectable para pruebas deterministas sin esperas reales.
   - `resolver_alerta_con_reporte` en `backend/api/services/reportes.py` envuelve la resolución en `@transaction.atomic` e impide sobrescribir `fecha_resolucion`, manteniendo intacto el cálculo de MTTR SQL.

3. **ORM optimizado sin PostGIS en este alcance:**
   - Para consultas de listado (`AnimalViewSet`, `AlertaViewSet`, `ReporteViewSet`), se sustituyó `prefetch_related('telemetria')` en memoria por `select_related` + `Subquery` anotadas con límite de `<= 4` consultas constantes e índices compuestos en migración `0004_indexes_and_constraints`.
   - La verificación espacial usa `shapely.geometry.Point` y `Polygon` en Python porque las geocercas activas de un predio son polígonos pequeños y así el proyecto ejecuta todas las migraciones y pruebas sobre SQLite local sin exigir extensión PostGIS en desarrollo, siendo compatible con PostgreSQL vía `DATABASE_URL`.

## Consecuencias y trade-offs

- **Ventaja:** el suite de 48 tests de Django + Channels corre sin servicios externos (`InMemoryChannelLayer` y SQLite) manteniendo `92%` de cobertura y latencia de prueba de segundos.
- **Límite asumido:** en un despliegue multi-worker de producción se debe reemplazar `InMemoryChannelLayer` por `channels_redis` y mover la evaluación geométrica pesada a PostGIS si la escala supera decenas de miles de geocercas simultáneas.
