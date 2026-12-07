"""Tasks V10 and Z28: the Caddyfile of the single container and of the two-container frontend is made from the
Compose one and keeps its headers and limits."""
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
make = runpy.run_path(str(ROOT / "deploy" / "single" / "make_caddyfile.py"))["make"]


def _compose() -> str:
    return (ROOT / "deploy" / "Caddyfile").read_text(encoding="utf-8")


def test_single_caddyfile_proxies_to_the_api_in_the_same_container():
    single = make(_compose())
    assert "reverse_proxy 127.0.0.1:8000 {" in single
    assert "api:8000" not in single
    # one client address for the api, resolved from the load balancer's header right to left
    assert "header_up X-Forwarded-For {client_ip}" in single
    assert "trusted_proxies static private_ranges" in single
    assert "trusted_proxies_strict" in single


def test_single_caddyfile_keeps_the_compose_headers_and_limits():
    compose, single = _compose(), make(_compose())
    for line in compose.splitlines():
        if "api:8000" not in line:
            assert line in single


def test_a_changed_compose_caddyfile_stops_the_build():
    try:
        make(_compose().replace("reverse_proxy api:8000", "reverse_proxy backend:8000"))
    except SystemExit as e:
        assert "changed" in str(e)
    else:
        raise AssertionError("expected SystemExit")


def test_two_container_frontend_takes_the_backend_address_and_proxies_from_the_environment():
    """Task Z28: the `docker run` frontend reaches the backend by name and trusts no proxy by default."""
    caddyfile = make(_compose(), "{$API_UPSTREAM:backend:8000}", "{$TRUSTED_PROXIES:127.0.0.1/32}")
    assert "reverse_proxy {$API_UPSTREAM:backend:8000} {" in caddyfile
    assert "trusted_proxies static {$TRUSTED_PROXIES:127.0.0.1/32}" in caddyfile
    assert "header_up X-Forwarded-For {client_ip}" in caddyfile
    dockerfile = (ROOT / "deploy" / "run" / "frontend.Dockerfile").read_text(encoding="utf-8")
    assert "--upstream '{$API_UPSTREAM:backend:8000}'" in dockerfile
    assert "--trusted '{$TRUSTED_PROXIES:127.0.0.1/32}'" in dockerfile
