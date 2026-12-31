# PRATISAAD backend. Build from the REPOSITORY ROOT (the drill scenario lives in Other_Files/simulator):
#   docker build -f 01_Source_Code/Backend/Dockerfile -t pratisaad-api .
#   docker run -p 8000:8000 --env-file 01_Source_Code/Backend/.env -v pratisaad-data:/data pratisaad-api
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    MALLOC_ARENA_MAX=2 \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1

# libgomp1: OpenMP runtime needed by LightGBM (compared in the SLA model card)
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app/backend
COPY 01_Source_Code/Backend/requirements.txt 01_Source_Code/Backend/constraints.txt ./
RUN pip install -r requirements.txt -c constraints.txt

COPY 01_Source_Code/Backend/ .
COPY 01_Source_Code/Other_Files/simulator/ /app/simulator/

# Database, photos and database copies live on one mounted disk. Without a disk they disappear with every deployment.
ENV DATABASE_URL=sqlite:////data/pratisaad.db \
    UPLOAD_DIR=/data/uploads \
    BACKUP_DIR=/data/backups
RUN mkdir -p /data && useradd --create-home --uid 10001 app && chown -R app /data /app \
    && chmod +x docker-entrypoint.sh

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s CMD python -c "import urllib.request,os; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8000\")}/api/health')"
# Starts as root only to take over the mounted disk; the server itself runs as the user "app" (uid 10001).
ENTRYPOINT ["./docker-entrypoint.sh"]
# One process on purpose: locks, live updates and request limits are kept in memory.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --timeout-graceful-shutdown 20"]
