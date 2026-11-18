FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# git : souvent utile à l'agent ; ca-certificates : HTTPS vers api.anthropic.com ;
# sqlite3 : commande de sauvegarde de la base (.backup)
RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates sqlite3 \
    && rm -rf /var/lib/apt/lists/*

# Utilisateur non-root. Les dossiers montés en volume sont créés ici avec le bon
# propriétaire, sinon Docker les crée en root et l'agent ne peut pas y écrire.
RUN useradd -m -u 1000 app \
    && mkdir -p /work /data /home/app/.claude \
    && chown -R app:app /work /data /home/app/.claude

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY --chown=app:app app/ ./app/

USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"

CMD ["uvicorn", "app.server:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
