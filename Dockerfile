# syntax=docker/dockerfile:1
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Зависимости ставятся отдельным слоем: при правке кода он берётся из кэша
COPY requirements.txt .
RUN pip install -r requirements.txt

# Пользователь без прав root; каталоги под тома создаются заранее, чтобы том унаследовал владельца
RUN useradd --create-home --uid 1000 app \
    && mkdir -p /app/staticfiles /app/media /app/logs \
    && chown -R app:app /app

COPY --chown=app:app . .
RUN chmod +x /app/entrypoint.sh

USER app
EXPOSE 8000
ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["gunicorn"]
