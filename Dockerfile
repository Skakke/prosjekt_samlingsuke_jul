# Bilde for Avvik Bane NOR-appen.
# Bygges og startes via docker-compose.yml (tjenesten «app»).

FROM python:3.13-slim

# uv fra det offisielle bildet, samme versjon som lokalt.
COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_NO_DEV=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Avhengigheter først, så de caches og ikke installeres på nytt ved hver kodeendring.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project

# Selve appen, migreringer og oppstartsskript.
COPY alembic.ini docker-entrypoint.sh ./
COPY migrations ./migrations
COPY src ./src
RUN uv sync --locked

# Kjør som vanlig bruker, ikke root. uploads/ må eies av denne brukeren.
RUN useradd --create-home --uid 1000 app \
    && mkdir -p /app/uploads \
    && chown app:app /app/uploads \
    && chmod +x /app/docker-entrypoint.sh
USER app

ENV PATH="/app/.venv/bin:$PATH" \
    UPLOAD_DIR=/app/uploads

EXPOSE 8000
ENTRYPOINT ["/app/docker-entrypoint.sh"]
