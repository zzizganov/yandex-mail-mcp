FROM ghcr.io/astral-sh/uv:0.13.13 AS uv
FROM python:3.14-alpine AS build
COPY --from=uv /uv /bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project --no-managed-python

FROM python:3.14-alpine
RUN apk upgrade --no-cache \
    && python -m pip uninstall -y pip \
    && rm -rf /usr/local/lib/python3.14/ensurepip
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY src /app/src
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 10001:10001
CMD ["/app/.venv/bin/uvicorn", "yandex_mail_mcp.server:create_app", "--factory", "--host", "0.0.0.0", "--port", "8080", "--no-access-log", "--limit-concurrency", "24"]
