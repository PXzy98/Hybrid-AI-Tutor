"""Q12: the security checks of a running deployment that can be made from outside (docs/SECURITY_REVIEW.md,
"Before the public deployment"; the server-side items are in docs/OPERATIONS.md, "Security check").

    python scripts/check_deployment.py https://tutor.example.edu
    python scripts/check_deployment.py https://localhost:8453 --http http://localhost:8090 --insecure

Checks: HTTP redirects to HTTPS; the security headers; API v1 off (its health check on); /metrics not
reachable; CSRF on a login without a token; only the web ports open. With an account (`CHECK_USERNAME` and
`CHECK_PASSWORD` in the environment, never on the command line): the session cookie is Secure, HttpOnly and
SameSite, and an unsafe request without the CSRF header is refused. `--lockout USERNAME` sends wrong passwords
for that account until the login limit answers: use an account made for the test, it ends up locked.

Prints one line per check and exits with 1 if any check failed. Sends no passwords other than the test
account's, and no course data.
"""

import argparse
import os
import socket
import sys
from urllib.parse import urlsplit

import httpx

# ports that must not answer from the internet (database, api, metrics, Grafana, Ollama, vLLM, SSH aside)
CLOSED = {5432: "PostgreSQL", 8000: "api", 8001: "api (dev)", 9090: "Prometheus", 3000: "Grafana",
          9100: "node exporter", 11434: "Ollama", 6379: "Redis", 8080: "SearXNG", 5000: "dev server"}
HEADERS = {
    "strict-transport-security": lambda v: "max-age=" in v,
    "content-security-policy": lambda v: "script-src 'self'" in v and "frame-ancestors 'none'" in v,
    "x-frame-options": lambda v: v.upper() == "DENY",
    "x-content-type-options": lambda v: v.lower() == "nosniff",
    "referrer-policy": lambda v: bool(v),
}

results: list[tuple[str, str, str]] = []


def check(name: str, ok: bool | None, detail: str = "") -> None:
    """ok: True pass, False fail, None a warning (to look at, not a failure)."""
    results.append(("PASS" if ok else "FAIL" if ok is False else "WARN", name, detail))


def web(base: str, http: str | None, client: httpx.Client) -> None:
    if http:
        r = client.get(http + "/", follow_redirects=False)
        location = r.headers.get("location", "")
        check("HTTP redirects to HTTPS", r.status_code in (301, 302, 307, 308) and location.startswith("https://"),
              f"{r.status_code} -> {location or '-'}")
    r = client.get(base + "/")
    check("the site answers over HTTPS", r.status_code == 200, str(r.status_code))
    for header, good in HEADERS.items():
        value = r.headers.get(header)
        check(f"header {header}", value is not None and good(value), value or "missing")
    check("no Server header", "server" not in r.headers, r.headers.get("server", ""))

    r = client.get(base + "/api/v1/health")
    check("/api/v1/health answers (health checks)", r.status_code == 200, str(r.status_code))
    r = client.get(base + "/api/v1/topics")
    check("API v1 is off", r.status_code == 404, str(r.status_code))
    for path in ("/metrics", "/api/metrics"):
        r = client.get(base + path)
        shown = "# HELP" in r.text or "# TYPE" in r.text
        check(f"{path} shows no metrics", not shown, str(r.status_code))
    r = client.get(base + "/api/v2/courses")
    check("a logged-out API request is refused", r.status_code == 401, str(r.status_code))
    r = client.post(base + "/api/v2/auth/login",
                    json={"username": "nobody@example.invalid", "password": "x" * 12})
    check("a login without the CSRF token is refused", r.status_code == 403, str(r.status_code))


def csrf(client: httpx.Client, base: str) -> str:
    return client.get(base + "/api/v2/auth/csrf").json()["csrf_token"]


def session(base: str, client: httpx.Client, username: str, password: str) -> None:
    token = csrf(client, base)
    r = client.post(base + "/api/v2/auth/login", json={"username": username, "password": password},
                    headers={"X-CSRF-Token": token})
    if r.status_code != 200:
        check("test account logs in", False, f"{r.status_code} (check CHECK_USERNAME and CHECK_PASSWORD)")
        return
    cookies = [v for k, v in r.headers.multi_items() if k.lower() == "set-cookie"]
    session_cookie = next((c for c in cookies if "httponly" in c.lower()), "")
    flags = session_cookie.lower()
    check("session cookie is Secure", "; secure" in flags)
    check("session cookie is HttpOnly", "httponly" in flags)
    check("session cookie is SameSite", "samesite=lax" in flags or "samesite=strict" in flags)
    token = r.headers.get("x-csrf-token", token)
    r = client.post(base + "/api/v2/auth/logout")  # no X-CSRF-Token
    check("an unsafe request without the CSRF header is refused", r.status_code == 403, str(r.status_code))
    client.post(base + "/api/v2/auth/logout", headers={"X-CSRF-Token": token})


def lockout(base: str, client: httpx.Client, username: str, limit: int = 35) -> None:
    """The account locks after `limits.accounts.max_failed_logins` (5), the client address after
    `login_failures_per_hour` (30)."""
    for attempt in range(1, limit + 1):
        r = client.post(base + "/api/v2/auth/login",
                        json={"username": username, "password": f"wrong-{attempt:04d}x"},
                        headers={"X-CSRF-Token": csrf(client, base)})
        if r.status_code in (423, 429) or (r.status_code == 403 and "lock" in r.text.lower()):
            check("repeated wrong passwords are stopped", True,
                  f"after {attempt} attempts: HTTP {r.status_code}")
            return
    check("repeated wrong passwords are stopped", False, f"still {r.status_code} after {limit} attempts")


def ports(host: str, web_ports: set[int]) -> None:
    # every address of the host, IPv6 included: a port can be closed on the A record and open on the AAAA one
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
        addresses = sorted({(info[0], info[4][0]) for info in infos})
    except socket.gaierror as e:
        check("no database, api, metrics or model port open", False, f"cannot resolve {host}: {e}")
        return
    open_ports = []
    for port, what in sorted(CLOSED.items()):
        if port in web_ports:
            continue
        for family, address in addresses:
            with socket.socket(family, socket.SOCK_STREAM) as s:
                s.settimeout(2)
                if s.connect_ex((address, port)) == 0:
                    open_ports.append(f"{port} ({what}) on {address}")
    check("no database, api, metrics or model port open", not open_ports,
          ", ".join(open_ports) or f"none open on {', '.join(a for _, a in addresses)}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("url", help="the site's HTTPS address, e.g. https://tutor.example.edu")
    ap.add_argument("--http", help="its plain HTTP address (default: the same host on port 80)")
    ap.add_argument("--insecure", action="store_true", help="accept a local certificate (Caddy's own CA)")
    ap.add_argument("--lockout", metavar="USERNAME", help="test the login limit on this throwaway account")
    ap.add_argument("--no-ports", action="store_true", help="skip the port check")
    a = ap.parse_args()
    base = a.url.rstrip("/")
    parts = urlsplit(base)
    http = a.http.rstrip("/") if a.http else f"http://{parts.hostname}"
    with httpx.Client(verify=not a.insecure, timeout=20) as client:
        web(base, http, client)
        if os.environ.get("CHECK_USERNAME") and os.environ.get("CHECK_PASSWORD"):
            with httpx.Client(verify=not a.insecure, timeout=20) as own:
                session(base, own, os.environ["CHECK_USERNAME"], os.environ["CHECK_PASSWORD"])
        else:
            check("session cookie and CSRF with an account", None,
                  "skipped: set CHECK_USERNAME and CHECK_PASSWORD")
        if a.lockout:
            with httpx.Client(verify=not a.insecure, timeout=20) as own:
                lockout(base, own, a.lockout)
    if not a.no_ports:
        ports(parts.hostname, {parts.port or 443, urlsplit(http).port or 80})
    for status, name, detail in results:
        print(f"{status}  {name}" + (f"  ({detail})" if detail else ""))
    failed = sum(s == "FAIL" for s, _, _ in results)
    print(f"\n{len(results) - failed} of {len(results)} passed" + (f", {failed} FAILED" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
