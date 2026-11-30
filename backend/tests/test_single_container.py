"""Task V10: the single container's Caddyfile is made from the Compose one and keeps its headers and
limits."""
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
