FROM python:3.13.16-slim-trixie@sha256:cf50a4f6ac4f026458b08d5222023d700ac806410dff5e9ca8728fa44f2b850f AS python-base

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
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*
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
