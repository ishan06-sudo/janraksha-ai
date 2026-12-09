FROM node:24-bookworm-slim AS web
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-fund
COPY frontend/ ./
# Browser tests are excluded from the runtime context.
RUN npm run build

FROM python:3.14-slim-bookworm AS runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 BIND_HOST=0.0.0.0 PORT=8080
WORKDIR /srv/janraksha
COPY backend/requirements.lock /tmp/requirements.lock
RUN pip install --no-cache-dir -r /tmp/requirements.lock \
    && groupadd --system --gid 10001 app \
    && useradd --system --no-log-init --uid 10001 --gid 10001 app \
    && install -d -o app -g app /srv/janraksha/.data
COPY backend/app/ backend/app/
COPY --from=web /src/frontend/dist/ frontend/dist/
USER 10001:10001
EXPOSE 8080
CMD ["python", "-m", "backend.app"]
