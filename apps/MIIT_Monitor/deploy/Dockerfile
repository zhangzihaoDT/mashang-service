FROM python:3.13-slim
WORKDIR /opt/miit-monitor
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MARKET_MONITOR_SNAPSHOT_DIR=/var/lib/market-monitor \
    GUNICORN_CMD_ARGS="--bind=0.0.0.0:80"
RUN pip install --no-cache-dir gunicorn==23.0.0
COPY backend/__main__.py backend/snapshot.py backend/web.py apps/MIIT_Monitor/backend/
COPY configs/sources.json apps/MIIT_Monitor/configs/
COPY frontend/index.html frontend/app.css frontend/app.js apps/MIIT_Monitor/frontend/
USER 10001:10001
EXPOSE 80
CMD ["gunicorn", "--workers=2", "apps.MIIT_Monitor.backend.web:create_app()"]
