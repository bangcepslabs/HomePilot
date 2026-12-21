FROM node:24.19.0-alpine3.23@sha256:244cc2b53f46f9e876304391d17682b0ddae9ac33491f4857e25e35a36ba7995 AS frontend-build
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.13.18-alpine3.25@sha256:8451adc2cf05f2fb0c76ef80e3a9f9b6866b1d20137f6d39e9dc955c41cb7f56 AS python-base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app/backend
WORKDIR /app

FROM python-base AS dependencies
COPY requirements.lock ./requirements.lock
RUN python -m pip install --no-cache-dir --prefix=/install -r requirements.lock

FROM python-base AS runtime
RUN addgroup -S -g 10001 homepilot \
    && adduser -S -D -H -u 10001 -G homepilot homepilot \
    && mkdir -p /data \
    && chown 10001:10001 /data
RUN apk update \
    && apk upgrade --no-cache \
    && rm -rf /var/cache/apk/*
COPY --from=dependencies /install/ /usr/local/
RUN rm -rf \
    /usr/local/lib/python3.13/site-packages/pip \
    /usr/local/lib/python3.13/site-packages/pip-*.dist-info \
    /usr/local/lib/python3.13/site-packages/setuptools \
    /usr/local/lib/python3.13/site-packages/setuptools-*.dist-info \
    /usr/local/lib/python3.13/site-packages/_distutils_hack \
    /usr/local/lib/python3.13/ensurepip \
    /usr/local/bin/pip /usr/local/bin/pip3 /usr/local/bin/pip3.13
COPY --chown=10001:10001 backend/ ./backend/
COPY --from=frontend-build --chown=10001:10001 /web/dist ./frontend-dist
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
RUN addgroup -S -g 10001 homepilot \
    && adduser -S -D -H -u 10001 -G homepilot homepilot
USER 10001:10001
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]
