# CAMPORT: Sistema de Monitoreo Ganadero en Tiempo Real

[![CI](https://github.com/BorBP/Proyecto-Integrado-Camport/actions/workflows/ci.yml/badge.svg)](https://github.com/BorBP/Proyecto-Integrado-Camport/actions/workflows/ci.yml)
![Python 3.11](https://img.shields.io/badge/Python-3.11-blue)
![Django 5.2](https://img.shields.io/badge/Django-5.2-092E20)
![React 19 + Vite](https://img.shields.io/badge/React_19-Vite_6-61DAFB)
![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)

Plataforma fullstack para monitoreo ganadero en tiempo real: visualización geográfica sobre mapas Leaflet, geocercas poligonales con Shapely, evaluación de signos vitales por WebSocket, gestión de alertas por rol y analítica operacional.

**[Probar la demo](https://camport-demo.vercel.app)**: entra con un clic como administrador o trabajador, sin registrarte. Puedes borrar, editar y resolver lo que quieras: los datos son ficticios y vuelven al inicio cuando la demo se apaga por falta de uso.

> **Aviso sobre los datos de telemetría:** En esta versión **los collares son simulados por software** mediante `python manage.py simulate_collars`. No se conecta hardware GPS/LoRaWAN real.

![Demo de CAMPORT: animales en movimiento sobre la geocerca, alertas de fiebre, resolución hacia reportes y panel de administración](docs/assets/camport-demo.gif)

*Demo local de 30 segundos con datos simulados: mapa en tiempo real, alertas, resolución con observaciones, historial de reportes y gestión de usuarios.*

---

## Qué problema resuelve

En predios ganaderos extensivos, detectar tarde fiebre, hipotermia, alteraciones cardíacas o fuga de animales fuera del potrero genera pérdidas productivas y sanitarias. CAMPORT centraliza:
- Ingesta autenticada y validada de telemetría (posición, temperatura corporal y frecuencia cardíaca) por WebSocket.
- Detección automática de anomalías respecto a umbrales fisiológicos y polígonos de geocerca, con control anti-spam por cooldown.
- Flujo de resolución idempotente de alertas hacia reportes auditables, exportación CSV protegida contra inyección de fórmulas y KPIs analíticos (MTTR y signos vitales por especie).

---

## Stack tecnológico

| Capa | Tecnologías |
|---|---|
| **Backend HTTP & ORM** | Python 3.11, Django 5.2 LTS, Django REST Framework, SimpleJWT, `django-environ`, `django-cors-headers` |
| **Tiempo real & Geometría** | Django Channels 4, Daphne (ASGI), `websockets`, Shapely 2 (`Point` / `Polygon`) |
| **Base de datos** | SQLite en desarrollo local; compatible con PostgreSQL vía `DATABASE_URL` |
| **Frontend** | React 19, Vite 6, React Router 6, Axios, Leaflet / React-Leaflet, `reconnecting-websocket` |
| **Calidad & CI** | Django `TestCase` / `ChannelsLive` (`WebsocketCommunicator`), Vitest + Testing Library + jsdom, `coverage`, `ruff`, GitHub Actions |

---

## Arquitectura

```mermaid
flowchart LR
    SIM["Simulador de Collares<br/>(manage.py simulate_collars)"] -->|"POST /api/token/"| API
    SIM -->|"WS subprotocol ['bearer', jwt]"| ASGI
    WEB["Frontend React + Vite<br/>(Mapa, Alertas, Admin)"] -->|"REST Bearer JWT"| API
    WEB -->|"WS subprotocol ['bearer', jwt]"| ASGI

    subgraph Backend Django 5.2 + Channels
        ASGI["AllowedHostsOriginValidator<br/>+ JWTAuthMiddleware"] --> CONSUMER["TelemetriaConsumer"]
        CONSUMER --> SER["TelemetriaInputSerializer"]
        SER --> DB[(SQLite / PostgreSQL)]
        CONSUMER --> ALERTS["services/alertas.py<br/>(Umbrales R10 + Cooldown)"]
        ALERTS --> DB
        ALERTS -->|"group_send"| CONSUMER
        API["REST ViewSets + services/reportes.py"] --> DB
    end
```

Detalle completo de diseño, middleware ASGI, índices y restricciones en [docs/arquitectura.md](docs/arquitectura.md) y en la decisión arquitectónica [docs/adr/001-websocket-subprotocolo-y-alertas.md](docs/adr/001-websocket-subprotocolo-y-alertas.md).

---

## Matriz de permisos (RBAC)

| Recurso | Anónimo | Cuenta de servicio (`api.add_telemetria`) | Trabajador (`is_staff=False`) | Administrador (`is_staff=True`) |
|---|---|---|---|---|
| `GET/POST/PUT/DELETE /api/users/` | 401 | 403 | 403 | Permitido |
| `GET /api/users/me/` | 401 | 200 | 200 | 200 |
| `GET /api/animales/` y `/api/geocercas/` | 401 | Lectura | Lectura | Lectura |
| `POST/PUT/PATCH/DELETE` animales y geocercas | 401 | 403 | 403 | Permitido |
| `GET /api/telemetria/` | 401 | Lectura | Lectura | Lectura |
| `POST /api/telemetria/` y envío por WS | 401 / Cierre | Permitido | 403 / Error WS | Permitido |
| `/api/alertas/` y `POST .../resolver/` | 401 | Lectura / resolver | Lectura / resolver | Lectura / resolver |
| `/api/alertas-usuario/` (bandeja propia) | 401 | Propias | Propias | Propias |
| `/api/reportes/`, CSV y `/estadisticas/` | 401 | Permitido | Permitido | Permitido |

---

## Destacados de Base de Datos y Analítica

- **Cero consultas N+1:** `AnimalViewSet` usa `select_related('geocerca', 'agregado_por')` + `Subquery` anotadas (`-timestamp, -id`) para resolver el último estado de todo el rebaño en `<= 4` consultas SQL constantes (en lugar de `6N+2` y escaneo en memoria). `GeocercaViewSet`, `AlertaViewSet`, `AlertaUsuarioViewSet` y `ReporteViewSet` ejecutan `<= 4` queries constantes.
- **Índices y `CheckConstraint`s:** Índices compuestos en `Telemetria(-timestamp)`, `Alerta(resuelta, -timestamp)`, `Alerta(animal, tipo_alerta, -timestamp)`, `AlertaUsuario(usuario, eliminada, leido)`, `Reporte(-fecha_generacion)` y `Geocerca(activa)`. Restricciones SQL en latitud/longitud/temperatura/BPM y `peso_kg > 0`.
- **Analítica SQL en un paso (`GET /api/reportes/estadisticas/`):** Calcula totales, alertas activas/resueltas, tasa de resolución, **MTTR promedio en segundos** (`Avg(fecha_resolucion - timestamp)` con `DurationField`), desglose por tipo y animal, y resumen de temperatura/BPM (`avg`, `min`, `max`, `reading_count`) agrupado por especie, con rango de fechas opcional (`fecha_inicio` / `fecha_fin`).
- **Integridad de reportes y CSV:** Resolución atómica e idempotente (`resolver_alerta_con_reporte`) que conserva la fecha original de resolución; exportación CSV con neutralización de inyección de fórmulas (`=`, `+`, `-`, `@`, `\t`, `\r`), `0.0` preservado, filtro inclusivo del día completo y `GET` sin mutaciones.

---

## Instalación y ejecución local (< 15 min)

### Requisitos previos
- Python **3.11+**
- Node.js **20+** (probado en CI con Node 22) y npm
- Git

### 1. Clonar y configurar variables de entorno

```bash
git clone https://github.com/BorBP/Proyecto-Integrado-Camport.git
cd Proyecto-Integrado-Camport
```

**macOS / Linux:**
```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
```

**Windows (PowerShell):**
```powershell
Copy-Item backend\.env.example backend\.env
Copy-Item frontend\.env.example frontend\.env
```

Genera una `SECRET_KEY` segura y define `SIMULATOR_PASSWORD` en `backend/.env`:
```bash
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

### 2. Configurar y levantar el Backend

**macOS / Linux:**
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
python manage.py migrate
python populate_db.py   # Solo con DEBUG=True; imprime credenciales iniciales una sola vez
python manage.py runserver
```

**Windows (PowerShell):**
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-dev.txt
python manage.py migrate
python populate_db.py
python manage.py runserver
```

### 3. Configurar y levantar el Frontend (nueva terminal)

**macOS / Linux / Windows:**
```bash
cd frontend
npm ci
npm run dev
```
La aplicación estará disponible en `http://localhost:5173` (o usa `.\start-frontend.ps1` en Windows).

### 4. Iniciar el simulador de collares (opcional, nueva terminal)

Configura `SIMULATOR_USERNAME=simulator` y `SIMULATOR_PASSWORD=<clave>` en `backend/.env` (o crea/actualiza la cuenta con `python manage.py ensure_simulator_user`).

**macOS / Linux:**
```bash
cd backend
source .venv/bin/activate
python manage.py simulate_collars
```

**Windows (PowerShell):**
```powershell
.\start-simulator.ps1
```

---

## Tests, linter y cobertura

**Backend (desde `backend/` con `SECRET_KEY` definida en `.env` o entorno):**
```bash
ruff check .
python manage.py check
python manage.py makemigrations --check --dry-run
coverage run manage.py test
coverage report --fail-under=80
```
Suite actual: **53 tests** (API, matriz RBAC, WebSocket con `WebsocketCommunicator`, servicio de alertas/cooldown, restricciones DB, exportación CSV y analítica) con **92% de cobertura de líneas** medida sobre el código de aplicación (omitiendo migraciones, tests, comandos CLI y scripts utilitarios según `backend/.coveragerc`).

**Frontend (desde `frontend/`):**
```bash
npm test
npm run build
```
Suite actual: **11 tests** de Vitest + Testing Library verificando el redireccionamiento a login para visitantes no autenticados, etiquetas accesibles y controles semánticos de tablero/tablas, más build de producción Vite sin errores (`React.lazy` para `/user` y `/admin`).

---

El script [`.github/test.sh`](.github/test.sh) corre ambas suites con una sola orden.

## Demo pública

[`vercel.json`](vercel.json) publica el frontend junto a un contenedor ([`backend/Dockerfile`](backend/Dockerfile)) que reúne la API, el WebSocket y el simulador, con una base SQLite descartable.

- El ingreso sin contraseña (`/api/demo/login/`) existe solo con `DEMO_MODE=true`; fuera de la demo responde 404.
- Las cuentas demo no tienen contraseña utilizable ni permisos de superusuario, y cada ingreso repara la suya si alguien la borró.
- La página se pausa a los 15 minutos, o tras un minuto en una pestaña oculta, para no mantener encendido el servidor.
- Si hay más de una instancia activa, dos visitantes pueden ver datos distintos.

## Equipo, aporte propio y uso de IA

- **Autoría del repositorio:** Proyecto académico desarrollado por **Boris Baier (`BorBP`)** (único autor registrado en el historial Git del repositorio).
- **Aporte y trabajo de endurecimiento:** Migración a Django 5.2 LTS, configuración por entorno sin secretos en código, control de acceso por rol (RBAC), autenticación JWT por subprotocolo WebSocket + validación estricta de telemetría, eliminación de duplicados, extracción del servicio puro de alertas con cooldown determinista, optimización SQL sin N+1, constraints en BD, endpoint analítico MTTR/especie, migración de CRA a Vite/Vitest y pipeline de CI en GitHub Actions.
- **Uso de IA:** Se utilizaron asistentes de IA como apoyo en refactoring, redacción de pruebas unitarias/integración y documentación; cada cambio fue verificado ejecutando el ciclo TDD (falla previa y pase posterior), `ruff`, `coverage` y los checks de CI.

---

## Límites conocidos

- **Simulación de hardware:** Los datos provienen del comando `simulate_collars`; no hay drivers ni protocolos de hardware físico (LoRaWAN/BLE/GPS real).
- **Channel layer en memoria:** `CHANNEL_LAYERS` usa `InMemoryChannelLayer`, válido para desarrollo y un único proceso ASGI; un despliegue multi-worker en producción requiere Redis (`channels_redis`).
- **Base de datos por defecto:** SQLite para desarrollo local; para concurrencia alta en producción configurar `DATABASE_URL` hacia PostgreSQL.
- **Cobertura frontend mínima:** Actualmente el frontend cuenta con prueba de humo de ruteo/autenticación y verificación de build; no incluye aún pruebas E2E automatizadas con navegador. El flujo completo se verificó manualmente en navegador (ver GIF de demo).

---

## Licencia

Este proyecto se distribuye bajo la licencia [MIT](LICENSE).
