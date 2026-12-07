"""Where a model connection may point (task Z6, guide 4.11: SSRF protection; acceptance M-31).

Checked when a connection is saved and again before every call (the name may resolve elsewhere later):
- only http(s) URLs without credentials in them;
- never link-local addresses (169.254.0.0/16 including cloud metadata, fe80::/10), the AWS metadata service's
  IPv6 address (fd00:ec2::254) or other special ranges (multicast, unspecified, reserved);
- never the system's own services (`llm.connections.system_hosts`: the Compose and docker run names, and the
  backend's own host name) nor their addresses, looked up again at most a minute later (containers get new
  addresses when they are recreated);
- never a network in `llm.connections.blocked_networks` (e.g. the VPC range of the database);
- never loopback, unless the host is an allowed trusted local host;
- external connections also never private ranges (10/8, 172.16/12, 192.168/16, fc00::/7): they must be public
  services;
- a trusted local connection (it receives original student text) only to a host of
  `llm.connections.trusted_local_hosts`, by default the host of VLLM_BASE_URL. With neither set
  (development) any private address is allowed.
"""
import asyncio
import ipaddress
import socket
import time
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx

# metadata services at addresses that are not link-local: AWS IMDS over IPv6 (Nitro instances)
METADATA_ADDRESSES = frozenset({ipaddress.ip_address("fd00:ec2::254")})
SYSTEM_TTL_SECONDS = 60


class UnsafeEndpoint(ValueError):
    """The URL may not be used for a model connection (the message is safe to show)."""


@dataclass(frozen=True)
class Rules:
    system_hosts: frozenset[str]
    trusted_local_hosts: frozenset[str]  # empty: no allow-list (development without VLLM_BASE_URL)
    blocked_networks: tuple
    # a service the deployment's own config names (SearXNG): any private or loopback host, as before M-31
    any_local_host: bool = False


def rules_from(settings) -> Rules:
    cfg = settings.llm.connections
    allowed = {h.strip().lower().rstrip(".") for h in cfg.trusted_local_hosts if h.strip()}
    if not allowed and settings.vllm_base_url:
        host = urlparse(settings.vllm_base_url).hostname
        if host:
            allowed.add(host.lower().rstrip("."))
    return Rules(system_hosts=frozenset(h.strip().lower() for h in cfg.system_hosts if h.strip()),
                 trusted_local_hosts=frozenset(allowed),
                 blocked_networks=tuple(ipaddress.ip_network(n, strict=False) for n in cfg.blocked_networks))


def _current_rules() -> Rules:
    from app.core.config import get_settings

    return rules_from(get_settings())


def service_rules(url: str) -> Rules:
    """For a service set in the deployment's config rather than by an administrator in the app (web
    search's SearXNG): the model-connection allow-list does not apply, and its own host is not refused."""
    rules = _current_rules()
    host = (urlparse(url).hostname or "").lower().rstrip(".")
    return Rules(system_hosts=rules.system_hosts - {host}, trusted_local_hosts=frozenset(),
                 blocked_networks=rules.blocked_networks, any_local_host=True)


def _addresses(host: str) -> list[ipaddress.IPv4Address | ipaddress.IPv6Address]:
    try:
        return [ipaddress.ip_address(host)]
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except socket.gaierror as e:
        raise UnsafeEndpoint(f"the host name {host!r} cannot be resolved") from e
    return [ipaddress.ip_address(info[4][0].split("%")[0]) for info in infos]


_system_cache: tuple[float, frozenset[str], frozenset] = (0.0, frozenset(), frozenset())


def _own_host_names() -> set[str]:
    try:
        return {socket.gethostname().lower()}
    except OSError:
        return set()


def _system_addresses(names: frozenset[str] | None = None) -> frozenset:
    """Addresses of the system's own services in this deployment and of this host (best effort: unknown names
    are skipped), cached for SYSTEM_TTL_SECONDS."""
    global _system_cache
    names = frozenset(names if names is not None else _current_rules().system_hosts) | _own_host_names()
    at, cached_names, cached = _system_cache
    if cached_names == names and time.monotonic() - at < SYSTEM_TTL_SECONDS:
        return cached
    found = set()
    for name in names:
        try:
            found.update(ipaddress.ip_address(i[4][0].split("%")[0])
                         for i in socket.getaddrinfo(name, None, type=socket.SOCK_STREAM))
        except (socket.gaierror, OSError, ValueError):
            continue
    found = {ip for ip in found if not ip.is_loopback}  # loopback has its own rule below
    _system_cache = (time.monotonic(), names, frozenset(found))
    return _system_cache[2]


def check_endpoint_url(url: str, *, trust: str, resolve=None, system=None,
                       rules: Rules | None = None) -> str:
    """The normalized URL, or UnsafeEndpoint."""
    rules = rules or _current_rules()
    resolve = resolve or _addresses
    parsed = urlparse((url or "").strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise UnsafeEndpoint("use an http(s) address, e.g. https://api.example.com/v1")
    if parsed.username or parsed.password:
        raise UnsafeEndpoint("do not put credentials in the address; use the API key field")
    host = parsed.hostname.lower().rstrip(".")
    if host in rules.system_hosts or host in _own_host_names():
        raise UnsafeEndpoint("this address belongs to the system itself")
    if host == "metadata.google.internal":
        raise UnsafeEndpoint("link-local and special addresses (e.g. cloud metadata) are not allowed")
    allowed_local = trust == "trusted_local" and (rules.any_local_host or host in rules.trusted_local_hosts)
    if trust == "trusted_local" and rules.trusted_local_hosts and not allowed_local:
        raise UnsafeEndpoint("a trusted local connection must use a host the deployment allows "
                             "(llm.connections.trusted_local_hosts, by default the host of VLLM_BASE_URL)")
    own = system() if system is not None else _system_addresses(rules.system_hosts)
    for ip in resolve(host):
        if ip in own:
            raise UnsafeEndpoint("this address belongs to the system itself")
        if (ip.is_link_local or ip.is_multicast or ip.is_unspecified or ip in METADATA_ADDRESSES
                or (ip.is_reserved and not ip.is_loopback)):
            raise UnsafeEndpoint("link-local and special addresses (e.g. cloud metadata) are not allowed")
        if any(ip in net for net in rules.blocked_networks):
            raise UnsafeEndpoint("this address is in a network the deployment blocks")
        if trust != "trusted_local" and (ip.is_private or ip.is_loopback):
            raise UnsafeEndpoint("an external connection must be a public address")
        if ip.is_loopback and not allowed_local:
            raise UnsafeEndpoint("a loopback address is allowed only for a trusted local host the deployment "
                                 "lists")
    return url.strip().rstrip("/")


class PinnedTransport(httpx.AsyncBaseTransport):
    """An httpx transport that resolves the host, checks every address and connects to a checked address,
    in one step per request, so a name cannot resolve to a safe address for the check and to an internal
    one for the connection (DNS rebinding). The Host header and TLS name stay the original host name."""

    def __init__(self, *, trust: str, resolve=None, system=None, inner=None,
                 rules: Rules | None = None) -> None:
        self.trust = trust
        self._rules = rules
        self._resolve = resolve or _addresses
        self._system = system  # None: the system's own addresses, looked up again after a minute
        self._given = inner
        self._inners: dict[int, object] = {}

    def _inner(self):
        """One connection pool per event loop (a pool belongs to the loop that opened it)."""
        if self._given is not None:
            return self._given
        loop = id(asyncio.get_running_loop())
        if loop not in self._inners:
            self._inners = {loop: httpx.AsyncHTTPTransport(retries=0)}
        return self._inners[loop]

    async def handle_async_request(self, request):
        host = request.url.host
        # ONE lookup: the addresses checked are the ones connected to. DNS blocks: off the event loop
        addresses = await asyncio.to_thread(self._resolve, host)
        await asyncio.to_thread(check_endpoint_url, str(request.url), trust=self.trust,
                                resolve=lambda _: addresses, system=self._system, rules=self._rules)
        try:
            ipaddress.ip_address(host)
            pinned = request  # already an address literal: checked above
        except ValueError:
            address = addresses[0]
            literal = f"[{address}]" if address.version == 6 else str(address)
            pinned = request
            pinned.url = request.url.copy_with(host=literal)
            port = request.url.port
            pinned.headers["Host"] = host if port in (None, 80, 443) else f"{host}:{port}"
            pinned.extensions = {**request.extensions, "sni_hostname": host}
        return await self._inner().handle_async_request(pinned)

    async def aclose(self) -> None:
        for inner in list(self._inners.values()):
            await inner.aclose()
