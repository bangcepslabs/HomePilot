FROM python:3.13.16-slim-bookworm@sha256:73aa5faee130c60da030e105ec971ccf57473fbd22ce73bd6fc9ba99a40b838d AS python-base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app/backend
WORKDIR /app

FROM python-base AS dependencies
COPY requirements.lock ./requirements.lock
RUN python -m pip install --no-cache-dir --prefix=/install -r requirements.lock

FROM python-base AS runtime
RUN groupadd --system --gid 10001 homepilot \
    && useradd --system --uid 10001 --gid homepilot --home-dir /app --no-create-home homepilot \
    && mkdir -p /data \
    && chown 10001:10001 /data
COPY --from=dependencies /install/ /usr/local/
COPY --chown=10001:10001 backend/ ./backend/
COPY --chown=10001:10001 alembic/ ./alembic/
COPY --chown=10001:10001 alembic.ini pyproject.toml ./
ENV PYTHONPATH=/app/backend
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).read()"]
CMD ["python", "-m", "homepilot.run"]

FROM python-base AS test
COPY requirements-dev.lock ./requirements-dev.lock
RUN python -m pip install --no-cache-dir -r requirements-dev.lock
COPY --chown=10001:10001 . .
RUN groupadd --system --gid 10001 homepilot \
    && useradd --system --uid 10001 --gid homepilot --home-dir /app --no-create-home homepilot
USER 10001:10001
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]
