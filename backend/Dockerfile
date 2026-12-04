FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd --gid 10001 ohlad \
    && useradd --uid 10001 --gid ohlad --shell /bin/sh --create-home ohlad \
    && chown ohlad:ohlad /app

COPY requirements.txt /app/
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=ohlad:ohlad . /app/

RUN SECRET_KEY="build-only-secret-key" \
    FIELD_ENCRYPTION_KEY="N2ZtX0Z0S0x3S0JtWjVzOHpYclV3Y0R6S0x3S0JtWjU=" \
    DATABASE_URL="sqlite:///:memory:" \
    python manage.py collectstatic --noinput

USER ohlad

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health/live/', timeout=3)" || exit 1

CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "3", "--timeout", "60", "config.wsgi:application"]
