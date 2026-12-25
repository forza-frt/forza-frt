FROM python:3.12-slim-trixie

# tesseract — OCR, postgresql-client — кнопка «Резервная копия», DejaVu — кириллица в PDF
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        tesseract-ocr tesseract-ocr-rus postgresql-client fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY alembic.ini ./
COPY migrations migrations
COPY app app

RUN useradd --system --uid 10001 bot && mkdir logs && chown bot logs
USER bot
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

# Миграции применяются при каждом старте; exec — чтобы бот корректно получал сигнал остановки
CMD ["sh", "-c", "alembic upgrade head && exec python -m app"]
