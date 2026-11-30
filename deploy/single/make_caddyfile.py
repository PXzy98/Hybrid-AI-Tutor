"""Make the single container's Caddyfile from the Compose one (task V10), so both keep the same headers
and limits.

Two changes: the api is on 127.0.0.1 in the same container, and X-Forwarded-For is trusted only from private
addresses (the load balancer in the same network), read right to left, so a client cannot choose the address
the login limits count. The api gets that one resolved address.

    python make_caddyfile.py deploy/Caddyfile /etc/caddy/Caddyfile
"""
import sys

REPLACEMENTS = [
    ("\tadmin off\n",
     ("\tadmin off\n"
      "\tservers {\n"
      "\t\ttrusted_proxies static private_ranges\n"
      "\t\ttrusted_proxies_strict\n"
      "\t}\n")),
    ("reverse_proxy api:8000 {\n",
     ("reverse_proxy 127.0.0.1:8000 {\n"
      "\t\t\theader_up X-Forwarded-For {client_ip}\n")),
]


def make(text: str) -> str:
    for old, new in REPLACEMENTS:
        if text.count(old) != 1:
            raise SystemExit(f"deploy/Caddyfile changed: expected {old.strip()!r} exactly once")
        text = text.replace(old, new)
    return text


if __name__ == "__main__":
    source, target = sys.argv[1:3]
    with open(source, encoding="utf-8") as f:
        result = make(f.read())
    with open(target, "w", encoding="utf-8", newline="\n") as f:
        f.write(result)
