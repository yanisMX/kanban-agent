# Étape de construction du front : Node n'existe que ici, jamais dans l'image finale.
FROM node:24.22.3-slim@sha256:873f586f3794f52281bd039bf02c048a0be08fde619338f9941bad1eb6b34530 AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --ignore-scripts
COPY web/ ./
RUN npm run build

FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# git : souvent utile à l'agent ; ca-certificates : HTTPS vers api.anthropic.com ;
# sqlite3 : commande de sauvegarde de la base (.backup)
RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates sqlite3 \
    && rm -rf /var/lib/apt/lists/*

# pandoc et Typst : versions et empreintes épinglées (x86_64), les mêmes que dans la CI
# (.github/workflows/ci.yml ; tests/test_conversion.py vérifie la concordance).
ARG PANDOC_VERSION=3.14
ARG PANDOC_SHA256=c5f4720cdefb3f7bdc5d07202ef579feef0d1370773c873804dd8fdaa8c4f1b8
ARG TYPST_VERSION=0.15.1
ARG TYPST_SHA256=a6d077d0a95eed5a2eba715b2dae06be954f624ccbf85758a03f389ded33118c
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl xz-utils \
    && curl -sSfL -o /tmp/pandoc.tar.gz \
       "https://github.com/jgm/pandoc/releases/download/${PANDOC_VERSION}/pandoc-${PANDOC_VERSION}-linux-amd64.tar.gz" \
    && echo "${PANDOC_SHA256}  /tmp/pandoc.tar.gz" | sha256sum -c - \
    && tar -xzf /tmp/pandoc.tar.gz -C /usr/local --strip-components=1 "pandoc-${PANDOC_VERSION}/bin/pandoc" \
    && curl -sSfL -o /tmp/typst.tar.xz \
       "https://github.com/typst/typst/releases/download/v${TYPST_VERSION}/typst-x86_64-unknown-linux-musl.tar.xz" \
    && echo "${TYPST_SHA256}  /tmp/typst.tar.xz" | sha256sum -c - \
    && tar -xJf /tmp/typst.tar.xz -C /usr/local/bin --strip-components=1 typst-x86_64-unknown-linux-musl/typst \
    && rm -f /tmp/pandoc.tar.gz /tmp/typst.tar.xz \
    && apt-get purge -y curl xz-utils && apt-get autoremove -y \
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
COPY --from=web --chown=app:app /web/dist /app/web-dist
ENV WEB_DIST=/app/web-dist
# Dans l'image, un proxy de sortie absent est une erreur de démarrage.
ENV EGRESS_PROXY_REQUIRED=1

USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"

CMD ["uvicorn", "app.server:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
