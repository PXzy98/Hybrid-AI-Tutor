# Backend image of the two-container deployment (task Z28): the api and the worker in one container, run with
# `docker run` next to the frontend image (deploy/run/frontend.Dockerfile) and a PostgreSQL 16 database.
# Build context: the repository root; the api image comes first:
#   docker build -f backend/Dockerfile -t scholarmind-api .
#   docker build -f deploy/run/backend.Dockerfile -t scholarmind-backend .
# Run: deploy/README.md, "Two containers with docker run". Exactly one backend container per database (login
# limits, the model gateway's queue and the web search cache live in the process).
ARG BASE_IMAGE=scholarmind-api
FROM ${BASE_IMAGE}
USER root
# tini: PID 1 that forwards stop signals to start.sh
RUN apt-get update && apt-get install -y --no-install-recommends tini && rm -rf /var/lib/apt/lists/*
COPY --chmod=755 deploy/run/start.sh /usr/local/bin/start.sh
COPY --chmod=755 deploy/run/healthcheck.sh /usr/local/bin/healthcheck.sh
# a Windows checkout may have turned the scripts into CRLF
RUN sed -i 's/\r$//' /usr/local/bin/start.sh /usr/local/bin/healthcheck.sh

# Course files, indexes and exports live in /app/var, the only volume. Production defaults
# (docker-compose.prod.yml): the session cookie only over HTTPS, API v1 off.
ENV DATA_DIR=/app/var \
    RAG__MATERIALS_DIR=/app/var/topics \
    AUTH__COOKIE_SECURE=true \
    API__V1_ENABLED=false

USER tutor
WORKDIR /app/backend
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=180s --retries=3 CMD ["/usr/local/bin/healthcheck.sh"]
ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/bin/start.sh"]
CMD []
