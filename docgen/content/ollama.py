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

# urllib.request.urlopen honours HTTP_PROXY / HTTPS_PROXY / ALL_PROXY
# from the environment. A proxy would route the prompt through a
# third party — the exact outcome the docgen "no third-party API"
# promise rules out. Build an opener with an empty ProxyHandler so
# every outbound call ignores the ambient proxy settings.
_NO_PROXY_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _is_loopback(url: str) -> bool:
    try:
        host = urllib.parse.urlparse(url).hostname or ""
    except ValueError:
        return False
    if host in ("localhost", ""):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class OllamaProvider:
    name = "ollama"

    def __init__(self) -> None:
        self._url = os.environ.get("OLLAMA_URL", _DEFAULT_URL).rstrip("/")
        self._model = os.environ.get("OLLAMA_MODEL", _DEFAULT_MODEL)
        # Safety gate: refuse a non-loopback Ollama URL unless the user
        # opts in explicitly. Otherwise a misconfigured OLLAMA_URL =
        # "http://attacker/" would silently ship every prompt off-box.
        if not _is_loopback(self._url) and os.environ.get("OLLAMA_ALLOW_REMOTE") != "1":
            raise RuntimeError(
                f"OLLAMA_URL={self._url!r} is not a loopback address. "
                "docgen refuses to send prompts off-machine by default. "
                "Set OLLAMA_ALLOW_REMOTE=1 if you really mean it."
            )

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
            raise RuntimeError(f"ollama unreachable at {self._url}: {err}") from err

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
