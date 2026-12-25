FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY pyproject.toml ./
COPY debrief_api ./debrief_api
RUN pip install --no-cache-dir . && useradd --create-home --uid 10001 appuser
COPY alembic.ini ./
COPY migrations ./migrations
USER appuser
EXPOSE 8001
CMD ["uvicorn", "debrief_api.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8001"]
