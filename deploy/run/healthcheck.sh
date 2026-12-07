#!/bin/sh
# Health of the backend container (task Z28): the api answers and the worker's heartbeat is fresh.
python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=4)" \
  && python -m app.worker --check
