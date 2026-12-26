FROM node:22-slim AS web
WORKDIR /src
ARG VITE_REPO_URL=https://github.com/commitBhoot/Snipleaf
ENV VITE_REPO_URL=$VITE_REPO_URL
COPY engine engine
COPY bench bench
COPY server/samples server/samples
COPY web web
RUN cd web && npm ci && npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 TIKTOKEN_CACHE_DIR=/app/.tiktoken
COPY engine engine
COPY server server
COPY --from=web /src/web/dist web/dist
RUN pip install --no-cache-dir -e engine -e server \
 && python -c "import tiktoken; tiktoken.get_encoding('o200k_base')" \
 && useradd --no-create-home app && chown -R app /app/.tiktoken
USER app
EXPOSE 8000
# --forwarded-allow-ips '': uvicorn must not trust X-Forwarded-For; the app derives the client from PROXY_HOPS itself
CMD ["sh", "-c", "exec uvicorn snipleaf_server.main:app --host 0.0.0.0 --port ${PORT:-8000} --forwarded-allow-ips ''"]
