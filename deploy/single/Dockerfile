# Single-container image (task V10): the api, the worker and the web server (Caddy with the built frontend) in
# one container, for hosts that run plain `docker run` instead of Docker Compose. The database is outside
# (for example Amazon RDS for PostgreSQL 16). Build context: the repository root; the api image comes first:
#   docker build -f backend/Dockerfile -t scholarmind-api .
#   docker build -f deploy/single/Dockerfile -t scholarmind .
# Run (deploy/README.md, "One container"; a host that ran the PACT version keeps -v /srv/pact:/app/var):
#   docker run -d --name scholarmind --restart unless-stopped -p 8080:8080 --env-file scholarmind.env \
#     -v /srv/scholarmind:/app/var scholarmind
#
# Behaviour is the Compose stack's: the same api image, the same Caddyfile (security headers, streamed answers,
# upload size), made from deploy/Caddyfile at build time by make_caddyfile.py. Only one container may run
# against a database (login limits, the model gateway's queue and the web search cache live in the process).
ARG BASE_IMAGE=scholarmind-api

FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ .
RUN npm run build

FROM caddy:2.11-alpine AS caddy

FROM ${BASE_IMAGE}
USER root
# tini: PID 1 that forwards stop signals; setcap: Caddy may bind 80 and 443 as the unprivileged user
RUN apt-get update && apt-get install -y --no-install-recommends tini libcap2-bin \
    && rm -rf /var/lib/apt/lists/*
COPY --from=caddy /usr/bin/caddy /usr/bin/caddy
RUN setcap cap_net_bind_service=+ep /usr/bin/caddy
COPY --from=web /web/dist /srv
COPY deploy/Caddyfile /tmp/Caddyfile.compose
COPY deploy/single/make_caddyfile.py /tmp/make_caddyfile.py
RUN mkdir -p /etc/caddy && python /tmp/make_caddyfile.py /tmp/Caddyfile.compose /etc/caddy/Caddyfile \
    && SITE_ADDRESS=:8080 caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile \
    && rm /tmp/Caddyfile.compose /tmp/make_caddyfile.py
COPY --chmod=755 deploy/single/entrypoint.sh deploy/single/healthcheck.sh /usr/local/bin/
# a Windows checkout may have turned the scripts into CRLF
RUN sed -i 's/\r$//' /usr/local/bin/entrypoint.sh /usr/local/bin/healthcheck.sh

# Course files, indexes, exports and Caddy's certificates all live in /app/var, the only volume.
# Production defaults (docker-compose.prod.yml): the session cookie only over HTTPS, API v1 off.
# SITE_ADDRESS ":8080" serves plain HTTP behind a load balancer that terminates HTTPS; a domain name makes Caddy
# obtain the certificate itself (publish ports 80 and 443 then).
ENV DATA_DIR=/app/var \
    RAG__MATERIALS_DIR=/app/var/topics \
    AUTH__COOKIE_SECURE=true \
    API__V1_ENABLED=false \
    SITE_ADDRESS=:8080 \
    XDG_DATA_HOME=/app/var/caddy \
    XDG_CONFIG_HOME=/tmp/caddy-config

USER tutor
WORKDIR /app/backend
EXPOSE 8080 80 443

HEALTHCHECK --interval=30s --timeout=10s --start-period=180s --retries=3 CMD ["/usr/local/bin/healthcheck.sh"]
ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/bin/entrypoint.sh"]
CMD []
