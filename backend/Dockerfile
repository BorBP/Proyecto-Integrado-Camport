# Imagen de la demo pública: API, WebSocket y simulador con datos descartables.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DEMO_MODE=true PORT=8080
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
# La base inicial viaja en la imagen para acortar el arranque en frío.
# Estas contraseñas aleatorias no se usan: cada ingreso demo las invalida.
RUN SECRET_KEY=build-only DATABASE_URL=sqlite:////app/seed.sqlite3 \
    sh -c 'python manage.py migrate --noinput && python populate_db.py' > /dev/null

RUN useradd --system camport
USER camport
EXPOSE 8080
CMD ["sh", "demo-entrypoint.sh"]
