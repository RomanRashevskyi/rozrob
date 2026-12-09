FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /srv/app

# Лише продакшн-залежності: усе після рядка "# dev" у requirements.txt відкидається
COPY requirements.txt .
RUN sed '/^# dev/,$d' requirements.txt > /tmp/requirements.prod.txt \
    && pip install -r /tmp/requirements.prod.txt

COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
COPY scripts ./scripts

# Не root: процес не має прав на запис у код, лише у каталог завантажень
RUN useradd --create-home --uid 10001 app \
    && mkdir -p /data/uploads \
    && chown app /data/uploads
USER app

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header"]
