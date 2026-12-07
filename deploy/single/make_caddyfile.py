"""Make the single container's Caddyfile from the Compose one (task V10), so both keep the same headers
and limits. The frontend image of the two-container deployment (task Z28) uses it too, with its own api
address and trusted proxies.

Two changes: the api is on 127.0.0.1 in the same container (`--upstream`), and X-Forwarded-For is trusted only
from private addresses (the load balancer in the same network; `--trusted`), read right to left, so a client
cannot choose the address the login limits count. The api gets that one resolved address.

    python make_caddyfile.py deploy/Caddyfile /etc/caddy/Caddyfile [--upstream ADDRESS] [--trusted RANGES]
"""
import argparse

SINGLE_UPSTREAM = "127.0.0.1:8000"
SINGLE_TRUSTED = "private_ranges"


def make(text: str, upstream: str = SINGLE_UPSTREAM, trusted: str = SINGLE_TRUSTED) -> str:
    replacements = [
        ("\tadmin off\n",
         ("\tadmin off\n"
          "\tservers {\n"
          f"\t\ttrusted_proxies static {trusted}\n"
          "\t\ttrusted_proxies_strict\n"
          "\t}\n")),
        ("reverse_proxy api:8000 {\n",
         (f"reverse_proxy {upstream} {{\n"
          "\t\t\theader_up X-Forwarded-For {client_ip}\n")),
    ]
    for old, new in replacements:
        if text.count(old) != 1:
            raise SystemExit(f"deploy/Caddyfile changed: expected {old.strip()!r} exactly once")
        text = text.replace(old, new)
    return text


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("source")
    ap.add_argument("target")
    ap.add_argument("--upstream", default=SINGLE_UPSTREAM)
    ap.add_argument("--trusted", default=SINGLE_TRUSTED)
    a = ap.parse_args()
    with open(a.source, encoding="utf-8") as f:
        result = make(f.read(), a.upstream, a.trusted)
    with open(a.target, "w", encoding="utf-8", newline="\n") as f:
        f.write(result)
