"""Content providers.

Given a `Plan` (from docgen.ask) and a target shape, a provider
returns the body text for each section — paragraph text and bullets.
Structure (which sections exist, in what order) comes from the
template/skeleton, not the provider. That split is what lets the
Ollama path and the rules path share everything upstream and
downstream of the one call that writes sentences.

Two providers ship:
  - rules.RulesProvider: fully offline, snippet library + templated prose.
  - ollama.OllamaProvider: optional, calls a local Ollama daemon.

`build_provider` reads config and returns the right one, falling
back to RulesProvider when Ollama isn't reachable.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Protocol


@dataclass
class SectionDraft:
    heading: str
    body: List[str] = field(default_factory=list)
    bullets: List[str] = field(default_factory=list)


@dataclass
class ContentDraft:
    title: str
    subtitle: str
    sections: List[SectionDraft] = field(default_factory=list)


class ContentProvider(Protocol):
    name: str

    def draft(self, template: str, topic: str, style: str) -> ContentDraft:
        """Return a ContentDraft with sections appropriate for the template."""
        ...


def build_provider(prefer: str = "auto") -> ContentProvider:
    """Pick a provider.

    `prefer` is one of:
      - "rules"  → always offline, never reaches out.
      - "ollama" → only Ollama; raises if unreachable.
      - "auto"   → try Ollama once; if that fails, fall back to rules.
    """
    if prefer == "rules":
        from .rules import RulesProvider
        return RulesProvider()
    if prefer == "ollama":
        from .ollama import OllamaProvider
        return OllamaProvider()
    # auto
    try:
        from .ollama import OllamaProvider
        prov = OllamaProvider()
        if prov.healthy():
            return prov
    except Exception:  # noqa: BLE001
        pass
    from .rules import RulesProvider
    return RulesProvider()
