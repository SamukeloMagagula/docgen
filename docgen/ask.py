"""Parse a natural-language ask into a structured plan.

Input looks like one of:
  "Create a modern PowerPoint about quantum computing"
  "Resume for a senior backend engineer"
  "Excel budget forecast for a tech startup"

Output is a `Plan`: template name, topic, style, and the output
format if the user named one. The parser is deliberately keyword-based
and deterministic — no model call, no guessing. If the user didn't
name a format or style, sensible defaults kick in from the template.

The planner's job ends with the plan. A content provider (rules.py
or ollama.py) turns the plan into a DocSpec.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

# Doc-type keywords → preferred template + output format.
_TYPE_HINTS = [
    (("powerpoint", "ppt", "slides", "slide deck", "presentation", "deck"),
     "slides", "pptx"),
    (("excel", "spreadsheet", "sheet", "xlsx", "forecast", "budget", "table"),
     "report", "xlsx"),
    (("resume", "cv"), "resume", "docx"),
    (("cover letter", "cover-letter"), "cover-letter", "docx"),
    (("meeting minutes", "minutes", "standup notes"), "meeting-minutes", "docx"),
    (("invoice", "bill"), "invoice", "xlsx"),
]

_STYLES = ("modern", "creative", "technical", "academic", "formal", "professional", "casual")

# Words that likely precede the topic in a free-form ask.
_TOPIC_LEADS = re.compile(
    r"\b(about|on|regarding|for|covering|explaining)\s+",
    re.IGNORECASE,
)
# Trailing conjunctions that typically end the topic phrase.
_TOPIC_TAIL = re.compile(
    r"\s+(?:in\s+(?:" + "|".join(_STYLES) + r")\s+style|style|tone|format)\b",
    re.IGNORECASE,
)


@dataclass
class Plan:
    template: str
    topic: str
    style: str = "professional"
    output_format: str = "docx"  # "docx" | "xlsx" | "pptx"


def _strip_filler(text: str) -> str:
    text = re.sub(r"\b(create|make|generate|produce|write|build)\b", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\b(a|an|the)\b", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def parse(ask_text: str) -> Plan:
    """Parse a free-form ask into a Plan. Never raises on messy input."""
    raw = (ask_text or "").strip()
    if not raw:
        return Plan(template="report", topic="Overview")

    lower = raw.lower()

    # Template + default output format
    template = "report"
    fmt = "docx"
    for keywords, tpl, default_fmt in _TYPE_HINTS:
        if any(k in lower for k in keywords):
            template = tpl
            fmt = default_fmt
            break

    # Explicit format override — user might say "word doc about X"
    if "word" in lower and template not in ("cover-letter", "resume"):
        fmt = "docx"
    if any(k in lower for k in ("xlsx", "excel")):
        fmt = "xlsx"
    if any(k in lower for k in ("pptx", "powerpoint", "slides", "deck")):
        fmt = "pptx"

    # Style
    style = "professional"
    for s in _STYLES:
        if s in lower:
            style = s
            break

    # Topic extraction: strip filler, then look for a lead word; failing
    # that, use everything after the first doc-type keyword.
    cleaned = _strip_filler(raw)
    topic: Optional[str] = None
    match = _TOPIC_LEADS.search(cleaned)
    if match:
        after = cleaned[match.end():]
        after = _TOPIC_TAIL.split(after, maxsplit=1)[0].strip()
        topic = after.strip(" ,.;:") or None
    if not topic:
        # Fallback: strip the type keyword and the style name, keep the rest.
        residue = cleaned
        for keywords, _, _ in _TYPE_HINTS:
            for k in keywords:
                residue = re.sub(rf"\b{re.escape(k)}\b", "", residue, flags=re.IGNORECASE)
        for s in _STYLES:
            residue = re.sub(rf"\b{s}\b", "", residue, flags=re.IGNORECASE)
        residue = re.sub(r"\s+", " ", residue).strip(" ,.;:")
        topic = residue or "Overview"

    # Title-case the topic for a cleaner document title.
    topic = " ".join(w.capitalize() if w.islower() else w for w in topic.split())

    return Plan(template=template, topic=topic, style=style, output_format=fmt)
