"""Web search for cloud answers that need recent information (task T13; guide 4.5 step 6a, rule 5).

The query always comes from `app.privacy.profiles.search_query()`; this package never sees the original
question. Chosen when the stack is deployed (`websearch.provider`, docs/WEB_SEARCH.md):
- `off`: no search, `web_search` returns no passages;
- `api`: a hosted search API with the Tavily request format (`TAVILY_API_KEY`); the allow-list is sent as
  `include_domains`;
- `openai`: OpenAI's own web search (Responses API `web_search` tool, `OPENAI_API_KEY`), restricted to
  the allow-list. A small model (`openai_model`) searches for the query and writes short findings that cite
  their pages; each cited page becomes a passage. Only the query leaves, as with `api`; the answer is still
  written by the course's cloud model from these passages;
- `searxng`: the self-hosted SearXNG of the `searxng` Compose profile (JSON API). With engines configured
  for the course type (`websearch.searxng_engines`: API-backed engines such as PubMed or arXiv, which are not
  blocked the way scraped web engines are) one query goes to those engines and only their results are kept;
  without, one `site:` query per allowed site goes to the instance's default engines.

Every result is checked again here: an https URL on an allowed site (or its subdomain), cleaned to plain text,
cut to `max_chars`, at most `max_results`, no duplicate URLs. Outbound requests go through the model gateway's
SSRF checks (`app.llm.ssrf`): the API must be a public address, SearXNG a deployment-internal one.

Results are cached per process for `cache_hours` (key: provider and its URL, limits, query, sites,
engines). Only the sanitized query and public pages are kept, never anything about the student.
"""
import asyncio
import re
import time
from html import unescape
from itertools import chain, zip_longest
from urllib.parse import urlparse

import httpx

from app.core.config import Settings, get_settings
from app.core.schemas import Chunk


class WebSearchError(RuntimeError):
    """The search service failed or answered something unusable (the message is safe to log)."""


def allowed_site(url: str, allowlist: list[str]) -> bool:
    """An https URL on one of the sites or its subdomains ("nih.gov" allows "www.ncbi.nlm.nih.gov")."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower().rstrip(".")
    if parsed.scheme != "https" or not host:
        return False
    sites = (s.lower().strip(".") for s in allowlist)
    return any(host == site or host.endswith("." + site) for site in sites)


def clean(text: str, max_chars: int) -> str:
    """Plain text: tags, scripts and repeated whitespace removed, cut at a word before `max_chars`."""
    text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", text or "")
    text = unescape(re.sub(r"(?s)<[^>]+>", " ", text))
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > max_chars:
        text = text[:max_chars].rsplit(" ", 1)[0] + " …"
    return text


def _passages(raw: list[dict], allowlist: list[str], cfg) -> list[Chunk]:
    seen: set[str] = set()
    out: list[Chunk] = []
    for r in raw:
        url = str(r.get("url") or "").strip()
        text = clean(str(r.get("content") or ""), cfg.max_chars)
        if not text or url in seen or not allowed_site(url, allowlist):
            continue
        seen.add(url)
        title = clean(str(r.get("title") or ""), 200) or urlparse(url).hostname or url
        score = r.get("score")
        out.append(Chunk(text=text, source=url, topic="web",
                         score=float(score) if isinstance(score, int | float) else 0.0,
                         metadata={"web": True, "title": title, "url": url}))
        if len(out) >= cfg.max_results:
            break
    return out


def _rules(url: str, trust: str):
    from app.llm.ssrf import service_rules

    # SearXNG is set in the deployment's config: the allow-list of model connections does not apply (M-31)
    return service_rules(url) if trust == "trusted_local" else None


def _check_url(url: str, trust: str) -> None:
    from app.llm.ssrf import check_endpoint_url

    # UnsafeEndpoint: a link-local or system address, or (for the API) a private one
    check_endpoint_url(url, trust=trust, rules=_rules(url, trust))


def _client(url: str, trust: str, timeout: float, transport) -> httpx.AsyncClient:
    from app.llm.ssrf import PinnedTransport

    _check_url(url, trust)
    pinned = PinnedTransport(trust=trust, rules=_rules(url, trust)) if transport is None else transport
    return httpx.AsyncClient(transport=pinned, timeout=timeout)


def _key(settings: Settings, provider: str) -> str:
    """The key of the chosen provider; each provider has its own (WEBSEARCH_API_KEY is the old name of
    TAVILY_API_KEY)."""
    if provider == "api":
        key, name = settings.tavily_api_key or settings.websearch_api_key, "TAVILY_API_KEY"
    else:
        key, name = settings.openai_api_key, "OPENAI_API_KEY"
    if key is None:
        raise WebSearchError(f"websearch.provider is {provider} but {name} is not set")
    return key.get_secret_value()


async def _search_api(query: str, allowlist: list[str], settings: Settings, transport) -> list[dict]:
    cfg = settings.websearch
    key = _key(settings, "api")
    body = {"query": query, "max_results": cfg.max_results * 2, "include_domains": allowlist,
            "search_depth": "basic", "include_answer": False}
    headers = {"Authorization": f"Bearer {key}"}
    async with _client(cfg.api_url, "external", cfg.timeout_s, transport) as client:
        r = await client.post(cfg.api_url, json=body, headers=headers)
    if r.status_code != 200:
        raise WebSearchError(f"search API answered {r.status_code}")
    return list(r.json().get("results") or [])


OPENAI_INSTRUCTIONS = (
    "Search the web for recent, reliable information about the query. Report what you found as short factual "
    "paragraphs, each citing the page it comes from. Do not give advice and do not ask questions.")
_MD_LINK = re.compile(r"\(?\[([^\]]*)\]\((https?://[^)\s]+)\)\)?")


def _strip_tracking(url: str) -> str:
    return re.sub(r"[?&]utm_source=openai$", "", url)


def _cited_passages(text: str, annotations: list[dict]) -> list[dict]:
    """One result per cited page: the paragraphs that cite it, without the inline links, in citation order."""
    found: dict[str, dict] = {}
    start = 0
    for para in re.split(r"(\n\s*\n|\n(?=\s*[-*\d]))", text):
        end = start + len(para)
        cited = [a for a in annotations if start <= int(a.get("start_index") or 0) < end]
        start = end
        content = re.sub(r"\s+", " ", _MD_LINK.sub("", para).replace("**", "")).strip(" -*")
        if not content:
            continue
        for a in cited:
            url = _strip_tracking(str(a.get("url") or ""))
            row = found.setdefault(url, {"url": url, "title": a.get("title") or "", "content": ""})
            if content not in row["content"]:
                row["content"] = (row["content"] + " " + content).strip()
    return [r for r in found.values() if r["url"]]


async def _search_openai(query: str, allowlist: list[str], settings: Settings, transport) -> list[dict]:
    cfg = settings.websearch
    key = _key(settings, "openai")
    body = {"model": cfg.openai_model, "instructions": OPENAI_INSTRUCTIONS, "input": query,
            "max_output_tokens": 700, "reasoning": {"effort": "none"}, "tool_choice": "required",
            "tools": [{"type": "web_search", "filters": {"allowed_domains": allowlist}}]}
    headers = {"Authorization": f"Bearer {key}"}
    async with _client(cfg.openai_url, "external", cfg.openai_timeout_s, transport) as client:
        r = await client.post(cfg.openai_url, json=body, headers=headers)
    if r.status_code != 200:
        raise WebSearchError(f"OpenAI search answered {r.status_code}")
    out = []
    for item in r.json().get("output") or []:
        for c in item.get("content") or []:
            if c.get("type") == "output_text":
                cites = [a for a in c.get("annotations") or [] if a.get("type") == "url_citation"]
                out += _cited_passages(c.get("text") or "", cites)
    return out


async def _search_searxng(query: str, allowlist: list[str], settings: Settings, transport,
                          engines: list[str]) -> list[dict]:
    cfg = settings.websearch
    url = cfg.searxng_url.rstrip("/") + "/search"
    async with _client(cfg.searxng_url, "trusted_local", cfg.timeout_s, transport) as client:
        async def one(q: str, extra: dict) -> dict:
            r = await client.get(url, params={"q": q, "format": "json", "safesearch": 1, **extra})
            if r.status_code != 200:
                raise WebSearchError(f"SearXNG answered {r.status_code}")
            return r.json()

        if engines:
            # an unknown engine name makes SearXNG fall back to its default (scraped) engines: keep only
            # results from the engines asked for
            wanted = {e.lower() for e in engines}
            data = await one(query, {"engines": ",".join(engines)})
            kept = [r for r in data.get("results") or [] if str(r.get("engine") or "").lower() in wanted]
            # SearXNG answers 200 when its engines fail (PubMed suspended after a 429, a parsing error):
            # every engine down is a failed search, not an empty one
            down = {str(e[0]).lower() for e in data.get("unresponsive_engines") or [] if e}
            if not kept and wanted <= down:
                raise WebSearchError(f"SearXNG: every engine failed ({', '.join(sorted(wanted))})")
            # arXiv still links its abstracts over http (the page is never fetched, only named)
            return [{**r, "url": "https://" + r["url"][len("http://"):]}
                    if str(r.get("url") or "").startswith("http://arxiv.org/") else r for r in kept]
        found = await asyncio.gather(*(one(f"{query} site:{site}", {}) for site in allowlist),
                                     return_exceptions=True)
    lists = [list(f.get("results") or []) for f in found if not isinstance(f, BaseException)]
    if not lists:
        raise WebSearchError("SearXNG failed for every site")
    # take the sites in turns, so one site cannot fill every slot
    return [r for r in chain.from_iterable(zip_longest(*lists)) if r is not None]


_cache: dict[tuple, tuple[float, list[Chunk]]] = {}
_CACHE_MAX = 1000


def clear_cache() -> None:
    _cache.clear()


async def web_search(query: str, allowlist: list[str], *, engines: list[str] | None = None,
                     settings: Settings | None = None,
                     transport: httpx.AsyncBaseTransport | None = None) -> list[Chunk]:
    """Cleaned passages from allowed sites for `query` (from `search_query()`); [] when search is off.
    `engines` (SearXNG only) are the course type's engines (`engines_for`)."""
    settings = settings or get_settings()
    cfg = settings.websearch
    provider = cfg.provider
    if provider == "off" or not query or not allowlist:
        return []
    engines = list(engines or []) if provider == "searxng" else []
    # everything that changes the passages is part of the key: another endpoint or limit is another entry
    where = {"api": cfg.api_url, "openai": f"{cfg.openai_url} {cfg.openai_model}"}.get(provider,
                                                                                    cfg.searxng_url)
    key = (provider, where, cfg.max_results, cfg.max_chars, query.strip().lower(), tuple(allowlist),
           tuple(engines))
    now = time.monotonic()
    hit = _cache.get(key) if cfg.cache_hours > 0 else None
    if hit is not None and hit[0] > now:
        return list(hit[1])
    if provider == "api":
        raw = await _search_api(query, allowlist, settings, transport)
    elif provider == "openai":
        raw = await _search_openai(query, allowlist, settings, transport)
    else:
        raw = await _search_searxng(query, allowlist, settings, transport, engines)
    found = _passages(raw, allowlist, cfg)
    if cfg.cache_hours > 0 and found:  # an empty answer may be a passing failure: not cached
        if len(_cache) >= _CACHE_MAX:
            _cache.pop(next(iter(_cache)))  # the oldest entry
        _cache[key] = (now + cfg.cache_hours * 3600, found)
    return list(found)


def allowlist_for(course_type: str | None, settings: Settings | None = None) -> list[str]:
    """The sites searched for a course type (`websearch.allowlist`; `general` when the type has none)."""
    lists = (settings or get_settings()).websearch.allowlist
    return list(lists.get(course_type or "general") or lists.get("general") or [])


def engines_for(course_type: str | None, settings: Settings | None = None) -> list[str]:
    """The SearXNG engines for a course type (`websearch.searxng_engines`; `general` when the type has none;
    [] means the instance's default engines with one `site:` query per allowed site)."""
    lists = (settings or get_settings()).websearch.searxng_engines
    return list(lists.get(course_type or "general") or lists.get("general") or [])
