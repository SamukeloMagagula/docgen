"""Rule-based content provider.

Composes section drafts from the snippet library. Nothing here hits
the network, nothing varies randomly across runs for the same input
(deterministic by design — the same ask produces the same document).

Quality ceiling is deliberately modest: output is template-y
boilerplate, suitable as a first draft the user then edits. That is
the honest contract for an offline, model-free generator.
"""

from __future__ import annotations

from typing import List

from . import ContentDraft, SectionDraft
from .snippets import SECTION_SKELETONS, lookup


_ROLE_TITLES = {
    "introduction": "Introduction",
    "background": "Background",
    "concepts": "Core concepts",
    "applications": "Applications",
    "challenges": "Challenges",
    "outlook": "Outlook",
    "conclusion": "Conclusion",
}


_STYLE_SUFFIXES = {
    "modern": " This section was written for a modern audience that prefers short, direct claims.",
    "creative": " The angle below is intentionally fresh — expect imagery and analogy more than a bullet list.",
    "technical": " Technical depth is prioritised; prefer precise claims over rhetorical flourishes.",
    "academic": " The treatment is formal and references the structure of a conventional academic piece.",
    "formal": " The register below is formal throughout.",
    "casual": " The register below is deliberately informal.",
    "professional": "",
}


def _fmt(template: str, topic: str) -> str:
    return template.replace("{topic}", topic)


class RulesProvider:
    name = "rules"

    def draft(self, template: str, topic: str, style: str) -> ContentDraft:
        topic = (topic or "the subject").strip() or "the subject"
        style_key = (style or "professional").lower()

        skeleton: List[str] = SECTION_SKELETONS.get(template, [])
        if not skeleton:
            # Template doesn't want prose from us — the builder will use
            # its own data-driven path. Return an empty draft so the
            # caller can detect that.
            return ContentDraft(title=topic, subtitle=style.title(), sections=[])

        bank = lookup(topic)
        suffix = _STYLE_SUFFIXES.get(style_key, "")

        sections: List[SectionDraft] = []
        for role in skeleton:
            sentences = bank.get(role) or []
            if not sentences:
                continue
            paragraph = " ".join(_fmt(s, topic) for s in sentences[:3]) + suffix
            bullets = [
                _fmt(s, topic).rstrip(".") for s in sentences[3:6]
            ] if len(sentences) > 3 else []
            sections.append(
                SectionDraft(
                    heading=_ROLE_TITLES.get(role, role.title()),
                    body=[paragraph.strip()],
                    bullets=bullets,
                )
            )

        subtitle = f"{style.title()} \u2022 drafted offline"
        return ContentDraft(title=topic, subtitle=subtitle, sections=sections)
