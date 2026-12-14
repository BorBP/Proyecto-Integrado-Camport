# Arquitectura Técnica de CAMPORT

## 1. Visión general

CAMPORT es un sistema fullstack de monitoreo ganadero en tiempo real con **Django 5.2 + Django Channels (ASGI/Daphne)** en el backend y **React 19 + Vite + Leaflet** en el frontend.

> **Importante:** Las lecturas GPS y de signos vitales provienen de un simulador por software (`python manage.py simulate_collars`). No existe integración con collares físicos ni pasarelas LoRaWAN en esta versión.

```mermaid
flowchart LR
    SIM["Simulador (cuenta servicio)<br/>python manage.py simulate_collars"] -->|"POST /api/token/ (JWT)"| API
    SIM -->|"WS subprotocol ['bearer', jwt]"| ORIGIN
    UI["Frontend React + Vite<br/>(Mapa Leaflet / Alertas / Admin)"] -->|"REST Bearer JWT"| API
    UI -->|"WS subprotocol ['bearer', jwt]"| ORIGIN

    subgraph Backend ASGI / Daphne
        ORIGIN["AllowedHostsOriginValidator"] --> MW["JWTAuthMiddleware<br/>(SimpleJWT + exp)"]
        MW --> WS["TelemetriaConsumer"]
        WS --> VAL["TelemetriaInputSerializer<br/>(rangos físicos + finitos)"]
        VAL --> DB[(SQLite dev / PostgreSQL)]
        WS --> SVC["services/alertas.py<br/>(evaluar_telemetria + AlertCooldownTracker)"]
        SVC --> DB
        SVC -->|"group_send('telemetria')"| WS
        API["DRF ViewSets<br/>(RBAC + Subquery + Aggregations)"] --> DB
    end
```

## 2. Seguridad y control de acceso

### Autenticación REST y WebSocket
- **REST API:** JWT de SimpleJWT (`ACCESS_TOKEN_LIFETIME = 5h`, `REFRESH_TOKEN_LIFETIME = 1d`). Toda ruta exige autenticación salvo `/api/token/` y `/api/token/refresh/`.
- **WebSocket (`/ws/telemetria/`):**
  - El navegador no permite cabeceras personalizadas `Authorization` en WebSocket y pasar el token en query string expone credenciales en logs HTTP/proxies. Por ello el cliente envía `["bearer", token]` en `Sec-WebSocket-Protocol`.
  - `AllowedHostsOriginValidator` valida `Origin` contra `ALLOWED_HOSTS`.
  - `JWTAuthMiddleware` extrae el token, lo valida con `AccessToken`, carga un usuario activo y guarda `token_exp`.
  - En `connect()`, el servidor responde únicamente `subprotocol="bearer"` (nunca devuelve el token).
  - En `receive()` y `telemetria_update()`, si `time.time() >= token_exp`, cierra la conexión con código `4001`.
  - Solo usuarios con permiso `api.add_telemetria` o `is_staff=True` pueden ingestar telemetría; los trabajadores tienen conexión WebSocket de solo lectura.
- **Ruta de simulación de emergencias:** `/api/simulate_emergency/<collar_id>/<type>/` exige `IsAdminUser` y solo se registra en `urls.py` cuando `DEBUG=True`.

### Matriz de permisos por rol (RBAC)

| Recurso | Anónimo | Cuenta de servicio (`api.add_telemetria`) | Trabajador (`is_staff=False`) | Administrador (`is_staff=True`) |
|---|---|---|---|---|
| `/api/users/` (listado/CRUD) | 401 | 403 | 403 | Lectura y CRUD completo |
| `/api/users/me/` | 401 | 200 | 200 (perfil propio) | 200 (perfil propio) |
| `/api/animales/` y `/api/geocercas/` | 401 | Lectura | Lectura | Lectura y CRUD completo |
| `/api/telemetria/` | 401 | Lectura y creación | Solo lectura | Lectura y creación |
| `WS /ws/telemetria/` (enviar datos) | Cierre 4001 | Permitido | Rechazado | Permitido |
| `/api/alertas/` y `/resolver/` | 401 | Lectura / resolver | Lectura y resolver | Lectura y resolver |
| `/api/alertas-usuario/` | 401 | Propias | Propias (leer, marcar, eliminar lógica, resolver) | Propias |
| `/api/reportes/`, CSV y `/estadisticas/` | 401 | Lectura / exportar | Lectura, CSV y estadísticas | Lectura, CSV y estadísticas |

## 3. Modelo de datos, rendimiento y analítica

### Índices y restricciones en base de datos (`0004_indexes_and_constraints`)
- **Índices:**
  - `Telemetria`: `(animal, -timestamp)` y `(-timestamp)`
  - `Alerta`: `(resuelta, -timestamp)` y `(animal, tipo_alerta, -timestamp)`
  - `AlertaUsuario`: `(usuario, eliminada, leido)` y `UniqueConstraint(fields=['alerta', 'usuario'])`
  - `Reporte`: `(-fecha_generacion)`
  - `Geocerca`: `(activa)`
- **Constraints (`CheckConstraint`):**
  - `Telemetria`: `latitud` en `[-90, 90]`, `longitud` en `[-180, 180]`, `temperatura_corporal` en `[25, 48]`, `frecuencia_cardiaca` en `[10, 260]`.
  - `Animal`: `peso_kg > 0`.
- **Integridad de modelos:**
  - `User.save()` valida con `is_password_usable` e `identify_hasher` para no corromper cuentas con contraseña inutilizable (`set_unusable_password()`).
  - `Animal.save()` calcula el `display_id` por máximo numérico dentro de `transaction.atomic()` con `select_for_update()`, evitando colisiones tras `OVINO-999`.

### Eliminación de consultas N+1 y endpoint analítico
- `AnimalViewSet` reemplaza `prefetch_related('telemetria')` (que cargaba toda la tabla en memoria y lanzaba `4N` consultas extra en `AnimalSerializer`) por `select_related('geocerca', 'agregado_por')` + `Subquery` anotadas para la última lectura (`order_by('-timestamp', '-id')`), ejecutando un número constante de consultas (`<= 4`).
- `GeocercaViewSet`, `AlertaViewSet`, `AlertaUsuarioViewSet` y `ReporteViewSet` usan `select_related` y `Count` anotado (`<= 4` queries constantes).
- Todos los ViewSets soportan paginación opcional mediante `?page=&page_size=` (`OptionalPageNumberPagination`) manteniendo compatibilidad con respuestas tipo arreglo cuando no se solicita página.
- `GET /api/reportes/estadisticas/` ejecuta agregaciones SQL en un paso: conteo total/activas/resueltas, `resolution_rate`, `mttr_seconds` (`Avg(fecha_resolucion - timestamp)` con `DurationField`), desglose por `tipo_alerta` y `animal`, y resumen de telemetría por `especie` (`avg/min/max` de temperatura y BPM), con filtros opcionales `fecha_inicio` / `fecha_fin` inclusivos.

### Servicio de alertas y exportación CSV
- `backend/api/services/alertas.py`:
  - `evaluar_telemetria(telemetria_data, geocerca)` es pura y evalúa los umbrales R10 (`temp > 40`, `temp < 37.5`, `fc > 120`, `fc < 40` y polígono Shapely cuando la geocerca está activa).
  - `AlertCooldownTracker` es thread-safe (`threading.Lock`) con reloj inyectable para pruebas deterministas sin `sleep`.
  - `procesar_alertas()` corre dentro de `@transaction.atomic` y usa `AlertaUsuario.objects.bulk_create(...)` excluyendo usuarios inactivos y cuentas de servicio (`is_staff=False` con `api.add_telemetria`).
- `backend/api/services/reportes.py`:
  - Resolución atómica e idempotente (`resolver_alerta_con_reporte`) que preserva el `fecha_resolucion` original (integridad de MTTR) y evita `IntegrityError` ante resoluciones concurrentes o repetidas.
  - Exportación CSV con neutralización de inyección de fórmulas (`=`, `+`, `-`, `@`, `\t`, `\r`), preservación de `0.0`, rango de fechas inclusivo en zona horaria local, HTTP 400 ante fechas inválidas y separación entre `GET` de solo lectura y `POST` que marca `exportado=True` atómicamente.
