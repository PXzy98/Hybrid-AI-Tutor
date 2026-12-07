# Frontend image of the two-container deployment (task Z28): the built frontend served by Caddy, which also
# forwards /api to the backend container. The same Caddyfile as the Compose proxy (headers, streamed answers,
# upload size), made from deploy/Caddyfile at build time by deploy/single/make_caddyfile.py.
#   docker build -f deploy/run/frontend.Dockerfile -t scholarmind-frontend .
# Settings (docker run -e):
#   API_UPSTREAM     where the backend is reached (default backend:8000, its name on a user-defined network)
#   SITE_ADDRESS     ":80" (default) plain HTTP behind a load balancer; a domain name makes Caddy obtain the
#                    certificate itself (publish ports 80 and 443 then)
#   TRUSTED_PROXIES  addresses whose X-Forwarded-For is trusted: "private_ranges" behind a load balancer in a
#                    private network; default 127.0.0.1/32 (none in practice: the client address is the peer's)
FROM node:22-slim AS build
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ .
RUN npm run build

FROM caddy:2.11-alpine AS caddyfile
RUN apk add --no-cache python3
COPY deploy/Caddyfile /tmp/Caddyfile.compose
COPY deploy/single/make_caddyfile.py /tmp/make_caddyfile.py
RUN python3 /tmp/make_caddyfile.py /tmp/Caddyfile.compose /tmp/Caddyfile \
      --upstream '{$API_UPSTREAM:backend:8000}' --trusted '{$TRUSTED_PROXIES:127.0.0.1/32}' \
    && caddy validate --config /tmp/Caddyfile --adapter caddyfile \
    && TRUSTED_PROXIES=private_ranges SITE_ADDRESS=:8080 caddy validate --config /tmp/Caddyfile --adapter caddyfile

FROM caddy:2.11-alpine
COPY --from=caddyfile /tmp/Caddyfile /etc/caddy/Caddyfile
COPY --from=build /web/dist /srv
EXPOSE 80 443
