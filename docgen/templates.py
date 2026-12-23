"""Templates: small functions that turn a `data` dict into a DocSpec.

Each template declares what its data dict must contain via a schema
(a list of required keys + a one-line human description); the CLI and
web UI read that to build a form or validate a JSON file.

Adding a template: write a function `build_<name>(data) -> DocSpec`,
and register it in `REGISTRY` with a schema. No renderer code needs
to change — templates produce the IR, renderers consume it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Dict, List

from .spec import DocSpec, Section, Table


@dataclass
class TemplateInfo:
    name: str
    description: str
    required_fields: List[str] = field(default_factory=list)
    example: Dict[str, object] = field(default_factory=dict)


# ---------------------------------------------------------------- resume ----


def build_resume(data: dict) -> DocSpec:
    name = str(data.get("name") or "Full Name")
    contact_bits = [
        str(data.get(k) or "")
        for k in ("email", "phone", "location", "website")
    ]
    contact = " \u2022 ".join([b for b in contact_bits if b])

    sections: List[Section] = []
    summary = str(data.get("summary") or "")
    if summary:
        sections.append(Section(heading="Summary", body=[summary]))

    experience = data.get("experience") or []
    if experience:
        bullets: List[str] = []
        for role in experience:
            if not isinstance(role, dict):
                continue
            header = f"{role.get('title', '')} — {role.get('company', '')}"
            dates = role.get("dates") or ""
            line = f"{header} ({dates})" if dates else header
            bullets.append(line.strip(" —"))
            for point in role.get("highlights", []) or []:
                bullets.append(f"    \u2022 {point}")
        sections.append(Section(heading="Experience", bullets=bullets))

    education = data.get("education") or []
    if education:
        bullets = []
        for e in education:
            if not isinstance(e, dict):
                continue
            bullets.append(
                f"{e.get('degree', '')} — {e.get('school', '')} ({e.get('year', '')})".strip(" —()")
            )
        sections.append(Section(heading="Education", bullets=bullets))

    skills = data.get("skills") or []
    if skills:
        sections.append(Section(heading="Skills", body=[", ".join(str(s) for s in skills)]))

    return DocSpec(title=name, subtitle=contact, sections=sections)


# -------------------------------------------------------- cover letter ----


def build_cover_letter(data: dict) -> DocSpec:
    applicant = str(data.get("applicant") or "Your Name")
    role = str(data.get("role") or "the position")
    company = str(data.get("company") or "")
    recipient = str(data.get("recipient") or "Hiring Team")
    today = datetime.now().strftime("%B %d, %Y")

    body = [
        today,
        f"Dear {recipient},",
        str(data.get("opening") or (
            f"I am writing to apply for {role}"
            + (f" at {company}" if company else "")
            + ". My background and interests align closely with what this role demands."
        )),
    ]
    middle = data.get("paragraphs") or []
    body.extend(str(p) for p in middle if p)
    body.append(str(data.get("closing") or (
        "Thank you for considering my application. I would welcome the chance to discuss how I can contribute."
    )))
    body.append("Sincerely,")
    body.append(applicant)

    return DocSpec(
        title=f"Cover Letter — {role}" + (f", {company}" if company else ""),
        sections=[Section(body=body)],
    )


# ------------------------------------------------------------ report ----


def build_report(data: dict) -> DocSpec:
    title = str(data.get("title") or "Report")
    author = str(data.get("author") or "")
    subtitle = str(data.get("subtitle") or datetime.now().strftime("%B %Y"))

    sections: List[Section] = []
    for raw in data.get("sections") or []:
        if not isinstance(raw, dict):
            continue
        tables: List[Table] = []
        for t in raw.get("tables") or []:
            if not isinstance(t, dict):
                continue
            tables.append(
                Table(
                    headers=[str(h) for h in (t.get("headers") or [])],
                    rows=[[str(c) for c in (r or [])] for r in (t.get("rows") or [])],
                    caption=str(t.get("caption") or ""),
                )
            )
        sections.append(
            Section(
                heading=str(raw.get("heading") or ""),
                level=int(raw.get("level") or 1),
                body=[str(p) for p in (raw.get("body") or [])],
                bullets=[str(b) for b in (raw.get("bullets") or [])],
                tables=tables,
            )
        )

    return DocSpec(title=title, subtitle=subtitle, author=author, sections=sections)


# ---------------------------------------------------- meeting minutes ----


def build_meeting_minutes(data: dict) -> DocSpec:
    topic = str(data.get("topic") or "Meeting")
    date = str(data.get("date") or datetime.now().strftime("%B %d, %Y"))
    attendees = data.get("attendees") or []
    agenda = data.get("agenda") or []
    decisions = data.get("decisions") or []
    actions = data.get("actions") or []

    sections: List[Section] = [
        Section(heading="Attendees", bullets=[str(a) for a in attendees]) if attendees else None,
        Section(heading="Agenda", bullets=[str(a) for a in agenda]) if agenda else None,
        Section(heading="Decisions", bullets=[str(d) for d in decisions]) if decisions else None,
    ]
    sections = [s for s in sections if s]

    if actions:
        rows: List[List[str]] = []
        for a in actions:
            if isinstance(a, dict):
                rows.append([
                    str(a.get("owner") or ""),
                    str(a.get("task") or ""),
                    str(a.get("due") or ""),
                ])
            else:
                rows.append(["", str(a), ""])
        sections.append(
            Section(
                heading="Action Items",
                tables=[Table(headers=["Owner", "Task", "Due"], rows=rows)],
            )
        )

    return DocSpec(title=f"Minutes — {topic}", subtitle=date, sections=sections)


# ----------------------------------------------------------- invoice ----


def build_invoice(data: dict) -> DocSpec:
    number = str(data.get("number") or "0001")
    from_party = str(data.get("from") or "")
    to_party = str(data.get("to") or "")
    date = str(data.get("date") or datetime.now().strftime("%Y-%m-%d"))
    due = str(data.get("due") or "")
    currency = str(data.get("currency") or "USD")

    items = data.get("items") or []
    rows: List[List[str]] = []
    total = 0.0
    for it in items:
        if not isinstance(it, dict):
            continue
        qty = float(it.get("qty") or 0)
        price = float(it.get("price") or 0)
        line_total = qty * price
        total += line_total
        rows.append([
            str(it.get("description") or ""),
            f"{qty:g}",
            f"{price:,.2f}",
            f"{line_total:,.2f}",
        ])
    rows.append(["", "", "Total", f"{total:,.2f} {currency}"])

    meta_rows = [
        ["Invoice #", number],
        ["Date", date],
        ["Due", due],
        ["From", from_party],
        ["To", to_party],
    ]

    sections = [
        Section(heading="Details", tables=[Table(headers=["Field", "Value"], rows=meta_rows)]),
        Section(heading="Items", tables=[Table(headers=["Description", "Qty", "Price", "Line total"], rows=rows)]),
    ]

    return DocSpec(
        title=f"Invoice {number}",
        subtitle=f"{from_party} \u2192 {to_party}" if from_party or to_party else "",
        sections=sections,
    )


# ------------------------------------------------------------ slides ----


def build_slides(data: dict) -> DocSpec:
    # `slides` key is a sibling of `sections` in the spec module — but
    # in this template we accept either, which is nicer for people
    # thinking in PowerPoint terms.
    title = str(data.get("title") or "Presentation")
    subtitle = str(data.get("subtitle") or "")
    raw = data.get("slides") or data.get("sections") or []
    sections: List[Section] = []
    for s in raw:
        if not isinstance(s, dict):
            continue
        sections.append(
            Section(
                heading=str(s.get("heading") or s.get("title") or ""),
                body=[str(p) for p in (s.get("body") or [])],
                bullets=[str(b) for b in (s.get("bullets") or [])],
            )
        )
    return DocSpec(title=title, subtitle=subtitle, sections=sections)


# --------------------------------------------------------- registry ----


Builder = Callable[[dict], DocSpec]

REGISTRY: Dict[str, TemplateInfo] = {
    "resume": TemplateInfo(
        name="resume",
        description="One-page resume with summary, experience, education, skills.",
        required_fields=["name"],
    ),
    "cover-letter": TemplateInfo(
        name="cover-letter",
        description="Cover letter with opening, body paragraphs, closing.",
        required_fields=["applicant", "role"],
    ),
    "report": TemplateInfo(
        name="report",
        description="General report: title, author, arbitrary sections with body / bullets / tables.",
        required_fields=["title"],
    ),
    "meeting-minutes": TemplateInfo(
        name="meeting-minutes",
        description="Meeting minutes with attendees, agenda, decisions, action-item table.",
        required_fields=["topic"],
    ),
    "invoice": TemplateInfo(
        name="invoice",
        description="Invoice with parties, line items, totals. Pairs naturally with the .xlsx renderer.",
        required_fields=["number", "from", "to", "items"],
    ),
    "slides": TemplateInfo(
        name="slides",
        description="Slide deck: one slide per entry with heading, body and bullets.",
        required_fields=["title", "slides"],
    ),
}

_BUILDERS: Dict[str, Builder] = {
    "resume": build_resume,
    "cover-letter": build_cover_letter,
    "report": build_report,
    "meeting-minutes": build_meeting_minutes,
    "invoice": build_invoice,
    "slides": build_slides,
}


def build(template_name: str, data: dict) -> DocSpec:
    key = template_name.lower().strip()
    if key not in _BUILDERS:
        raise KeyError(
            f"unknown template {template_name!r}; known: {', '.join(sorted(_BUILDERS))}"
        )
    return _BUILDERS[key](data or {})


def build_from_plan(plan, provider) -> DocSpec:
    """Build a DocSpec from an `ask.Plan` by letting the content
    provider draft the sections (rules or ollama), then dropping the
    draft into the appropriate template.

    Templates like `report` and `slides` expect prose and fit the
    draft directly. Data-driven templates (resume, invoice,
    cover-letter, meeting-minutes) ignore the draft and use the
    plan's topic as their title — the ask path isn't useful for those
    without structured input, so we hand back a near-empty document
    the user can fill in rather than making up personal details.
    """
    # Local imports avoid a cycle with docgen.content importing spec.
    draft = provider.draft(plan.template, plan.topic, plan.style)

    if plan.template == "slides":
        slides_data = {
            "title": draft.title or plan.topic,
            "subtitle": draft.subtitle,
            "slides": [
                {
                    "heading": s.heading,
                    "body": s.body,
                    "bullets": s.bullets,
                }
                for s in draft.sections
            ],
        }
        return build_slides(slides_data)

    if plan.template == "report":
        report_data = {
            "title": draft.title or plan.topic,
            "subtitle": draft.subtitle,
            "sections": [
                {
                    "heading": s.heading,
                    "body": s.body,
                    "bullets": s.bullets,
                }
                for s in draft.sections
            ],
        }
        return build_report(report_data)

    # Data-driven templates: stub the title only.
    stub_data = {
        "resume": {"name": plan.topic},
        "cover-letter": {"applicant": plan.topic, "role": plan.topic},
        "invoice": {"number": "0001"},
        "meeting-minutes": {"topic": plan.topic},
    }.get(plan.template, {})
    return build(plan.template, stub_data)
