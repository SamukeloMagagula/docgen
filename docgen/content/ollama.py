"""Ollama content provider.

Calls a locally running Ollama daemon (`ollama serve`) at
`http://127.0.0.1:11434`. The daemon runs on the user's own machine;
no third-party API is involved. If the daemon is not reachable, the
provider raises — `build_provider("auto")` catches that and falls
back to RulesProvider so the "it works offline" baseline stays
intact.

Environment override: `OLLAMA_URL` to change the endpoint,
`OLLAMA_MODEL` to change the model (default: llama3).

The request is tightly scoped: one prompt, one reply, no streaming,
a hard timeout. The body it asks for is JSON (sections array), which
we parse strictly — a malformed reply falls back to a single-section
draft rather than crashing.
"""

from __future__ import annotations

import ipaddress
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import List

from . import ContentDraft, SectionDraft
from .snippets import SECTION_SKELETONS


_DEFAULT_URL = "http://127.0.0.1:11434"
_DEFAULT_MODEL = "llama3"
_TIMEOUT = 60

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse HTTP redirects.

    Without this, a loopback-passing URL that 302s to an external host
    would bypass the gate: `_is_loopback` only checks the URL we hand
    urllib, not whatever that URL points at. Returning None from
    `redirect_request` turns the redirect into an HTTPError instead
    of a follow-through.
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ARG002
        return None


# urllib.request.urlopen honours HTTP_PROXY / HTTPS_PROXY / ALL_PROXY
# from the environment. A proxy would route the prompt through a
# third party — the exact outcome the docgen "no third-party API"
# promise rules out. Build an opener with an empty ProxyHandler plus
# a no-op redirect handler so every outbound call ignores the ambient
# proxy settings AND a 302 away from loopback cannot escape the gate.
_NO_PROXY_OPENER = urllib.request.build_opener(
    urllib.request.ProxyHandler({}),
    _NoRedirect(),
)


def _parse_endpoint(url: str) -> "tuple[str, str, int | None] | None":
    """Return `(scheme, host, port)` if `url` is a usable http(s)
    endpoint with a non-empty hostname. Returns None for anything
    malformed — the caller treats None as "not a loopback endpoint".

    Fail-closed: a scheme-less, hostname-less, unknown-scheme or
    bad-port URL never reads as loopback. Rebuilding the request URL
    from this tuple (see `OllamaProvider.__init__`) stops any later
    parser differential from mattering: we validate and send the same
    normalised form.

    One try/except covers urlparse + .hostname + .port — any of them
    can raise ValueError on hostile input (e.g. a non-numeric port).
    """
    try:
        parsed = urllib.parse.urlparse(url)
        scheme = (parsed.scheme or "").lower()
        host = (parsed.hostname or "").lower()
        port = parsed.port
    except ValueError:
        return None
    if scheme not in ("http", "https") or not host:
        return None
    return scheme, host, port


def _is_loopback_endpoint(endpoint: "tuple[str, str, int | None] | None") -> bool:
    if not endpoint:
        return False
    _scheme, host, _port = endpoint
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _safe_endpoint_label(endpoint: "tuple[str, str, int | None] | None") -> str:
    """A log-safe rendering of the endpoint: scheme + hostname only.

    Strips userinfo, path, query, fragment so a credential or an
    internal path never ends up in an error message that reaches
    stderr or the web UI's 400 body.
    """
    if not endpoint:
        return "<malformed OLLAMA_URL>"
    scheme, host, _port = endpoint
    return f"{scheme}://{host}"


class OllamaProvider:
    name = "ollama"

    def __init__(self) -> None:
        raw = os.environ.get("OLLAMA_URL", _DEFAULT_URL).strip()
        # Single parse. Any ValueError inside urlparse/.hostname/.port
        # is folded into "endpoint is None" so bad input never reaches
        # the request path.
        endpoint = _parse_endpoint(raw)
        self._model = os.environ.get("OLLAMA_MODEL", _DEFAULT_MODEL)
        self._endpoint_label = _safe_endpoint_label(endpoint)

        allow_remote = os.environ.get("OLLAMA_ALLOW_REMOTE") == "1"
        if endpoint is None:
            # `from None` suppresses the exception-chain so the raw
            # ValueError string (which may quote parts of OLLAMA_URL)
            # never reaches logs or the HTTP response.
            raise RuntimeError("OLLAMA_URL is not a valid http(s) URL.") from None
        if not _is_loopback_endpoint(endpoint) and not allow_remote:
            raise RuntimeError(
                f"{self._endpoint_label} is not a loopback address. "
                "docgen refuses to send prompts off-machine by default. "
                "Set OLLAMA_ALLOW_REMOTE=1 if you really mean it."
            ) from None

        # Rebuild the base URL from the validated tuple so the URL we
        # send is the one we validated.
        scheme, host, port = endpoint
        netloc = f"{host}:{port}" if port else host
        self._url = f"{scheme}://{netloc}"

    def healthy(self) -> bool:
        """Cheap probe: GET /api/tags. Returns False on any error so
        the auto-selector can fall back silently when the daemon is
        down or unreachable."""
        try:
            with _NO_PROXY_OPENER.open(self._url + "/api/tags", timeout=2) as resp:
                return 200 <= resp.status < 300
        except Exception:  # noqa: BLE001
            return False

    def draft(self, template: str, topic: str, style: str) -> ContentDraft:
        skeleton: List[str] = SECTION_SKELETONS.get(template, [])
        if not skeleton:
            # Template doesn't call for generated prose.
            return ContentDraft(title=topic, subtitle=style.title(), sections=[])

        prompt = _build_prompt(topic, style, skeleton)
        payload = {
            "model": self._model,
            "prompt": prompt,
            "stream": False,
            # Tell Ollama we want JSON back — supported models honour it.
            "format": "json",
            "options": {"temperature": 0.4},
        }
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            self._url + "/api/generate",
            data=data,
            headers={"Content-Type": "application/json"},
        )
        try:
            with _NO_PROXY_OPENER.open(req, timeout=_TIMEOUT) as resp:
                body = resp.read().decode("utf-8")
        except urllib.error.URLError as err:
            # Narrow label (scheme + host only) in the error.
            raise RuntimeError(
                f"ollama unreachable at {self._endpoint_label}: {err}"
            ) from err

        wrapper = json.loads(body)
        raw = wrapper.get("response") or "{}"
        return _parse_reply(raw, topic, style, skeleton)


def _build_prompt(topic: str, style: str, skeleton: List[str]) -> str:
    sections_list = "\n".join(f"- {s}" for s in skeleton)
    return (
        f"Draft a {style} document about \"{topic}\".\n\n"
        "Return ONLY JSON matching this exact shape:\n"
        '{\n  "title": "...",\n  "subtitle": "...",\n  "sections": [\n'
        '    {"heading": "...", "body": ["paragraph"], "bullets": ["point", "point"]}\n'
        "  ]\n}\n\n"
        "Include exactly one section per role, in this order:\n"
        f"{sections_list}\n\n"
        "Rules: each section has one short body paragraph and 3 bullets. "
        "Each bullet is a complete sentence. Do not invent sections. No prose outside the JSON."
    )


def _parse_reply(raw: str, topic: str, style: str, skeleton: List[str]) -> ContentDraft:
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError:
        # Model ignored the format instruction. Return a minimal
        # single-section draft so the pipeline still produces a file.
        return ContentDraft(
            title=topic,
            subtitle=f"{style.title()} \u2022 ollama returned non-JSON",
            sections=[SectionDraft(heading="Notes", body=[raw[:1000].strip()])],
        )
    if not isinstance(obj, dict):
        return ContentDraft(title=topic, subtitle=style.title(), sections=[])
    sections: List[SectionDraft] = []
    for s in obj.get("sections") or []:
        if not isinstance(s, dict):
            continue
        sections.append(
            SectionDraft(
                heading=str(s.get("heading") or ""),
                body=[str(p) for p in (s.get("body") or []) if p],
                bullets=[str(b) for b in (s.get("bullets") or []) if b],
            )
        )
    return ContentDraft(
        title=str(obj.get("title") or topic),
        subtitle=str(obj.get("subtitle") or f"{style.title()} \u2022 drafted via Ollama"),
        sections=sections,
    )
