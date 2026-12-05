"""Q6: while the database restarts, API v2 answers 503 with a sentence and a code, not a bare 500."""
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.api.v2.errors import DATABASE_DOWN
from app.main import create_app


def _down():
    raise OperationalError("SELECT 1", {}, Exception("connection refused"))


def test_a_database_outage_is_a_503_with_a_sentence():
    app = create_app()
    app.add_api_route("/api/v2/q6-down", _down)
    app.add_api_route("/api/v1/q6-down", _down)
    client = TestClient(app, raise_server_exceptions=False)
    r = client.get("/api/v2/q6-down")
    assert r.status_code == 503 and r.json() == {"detail": DATABASE_DOWN, "code": "unavailable"}
    assert "connection refused" not in r.text and "SELECT" not in r.text
    old = client.get("/api/v1/q6-down")  # v1 is frozen
    assert old.status_code == 500 and old.text == "Internal Server Error"
