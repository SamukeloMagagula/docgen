"""Tests for the ask pipeline (prompt parser + rules provider).

We don't test Ollama here — it needs a live daemon. The auto
provider falls back to rules when Ollama is unreachable, which is
what the tests exercise.
"""

from __future__ import annotations

import pytest

from docgen import ask as ask_mod, render_docx, render_pptx, render_xlsx, templates
from docgen.content import build_provider
from docgen.content.rules import RulesProvider


# ---- parser ---------------------------------------------------------------


def test_parse_detects_slides():
    plan = ask_mod.parse("Create a modern PowerPoint about quantum computing")
    assert plan.template == "slides"
    assert plan.output_format == "pptx"
    assert plan.style == "modern"
    assert "quantum" in plan.topic.lower()


def test_parse_detects_excel():
    plan = ask_mod.parse("Excel budget forecast for a tech startup")
    assert plan.output_format == "xlsx"
    assert "startup" in plan.topic.lower()


def test_parse_defaults_to_report():
    plan = ask_mod.parse("renewable energy")
    # No explicit doc type → report + docx.
    assert plan.template == "report"
    assert plan.output_format == "docx"


def test_parse_empty_prompt_is_safe():
    plan = ask_mod.parse("")
    assert plan.template == "report"
    assert plan.topic


def test_parse_resume_keyword():
    plan = ask_mod.parse("Resume for a senior backend engineer")
    assert plan.template == "resume"


# ---- rules provider ------------------------------------------------------


def test_rules_provider_drafts_report_sections():
    p = RulesProvider()
    draft = p.draft("report", "artificial intelligence", "professional")
    assert draft.title
    assert len(draft.sections) >= 4
    # AI-specific snippets should appear.
    all_body = " ".join(" ".join(s.body) for s in draft.sections)
    assert "transformer" in all_body or "neural" in all_body or "intelligence" in all_body.lower()


def test_rules_provider_handles_unknown_topic_via_generic():
    # Topic nothing in the snippet bank matches — generic set must
    # still produce sections instead of returning nothing.
    p = RulesProvider()
    draft = p.draft("report", "widget manufacturing", "professional")
    assert len(draft.sections) >= 4
    # Topic should be substituted into the generic sentences.
    all_body = " ".join(" ".join(s.body) for s in draft.sections)
    assert "widget manufacturing" in all_body.lower()


def test_rules_provider_empty_for_data_driven_templates():
    # Resume/invoice don't take generated prose — provider returns
    # an empty-section draft so the caller routes to the data-driven
    # path instead of writing hallucinated personal details.
    p = RulesProvider()
    assert p.draft("resume", "Ada", "professional").sections == []
    assert p.draft("invoice", "whatever", "professional").sections == []


# ---- end-to-end via build_from_plan --------------------------------------


@pytest.mark.parametrize("prompt,ext,render", [
    ("Create a modern PowerPoint about quantum computing", "pptx", render_pptx.render),
    ("Professional Word report on renewable energy", "docx", render_docx.render),
    ("Excel report about widget manufacturing", "xlsx", render_xlsx.render),
])
def test_end_to_end_ask_produces_file(tmp_path, prompt, ext, render):
    plan = ask_mod.parse(prompt)
    # Force `rules` so the test never touches a daemon.
    provider = build_provider("rules")
    doc = templates.build_from_plan(plan, provider)
    out = tmp_path / f"doc.{ext}"
    render(doc, out)
    assert out.exists() and out.stat().st_size > 1000


def test_ollama_provider_refuses_remote_url_by_default(monkeypatch):
    # Constructing OllamaProvider against a non-loopback URL without
    # the explicit opt-in must raise; otherwise a stray OLLAMA_URL
    # could ship prompts off-box silently.
    from docgen.content.ollama import OllamaProvider
    monkeypatch.setenv("OLLAMA_URL", "http://example.com:11434")
    monkeypatch.delenv("OLLAMA_ALLOW_REMOTE", raising=False)
    with pytest.raises(RuntimeError):
        OllamaProvider()


def test_ollama_provider_accepts_loopback(monkeypatch):
    # Loopback (127.0.0.1, ::1, localhost) must construct without opt-in.
    from docgen.content.ollama import OllamaProvider
    for host in ("127.0.0.1", "localhost", "[::1]"):
        monkeypatch.setenv("OLLAMA_URL", f"http://{host}:11434")
        # Shouldn't raise.
        OllamaProvider()


def test_ollama_provider_remote_with_opt_in(monkeypatch):
    # Explicit opt-in lets a remote URL through.
    from docgen.content.ollama import OllamaProvider
    monkeypatch.setenv("OLLAMA_URL", "http://10.0.0.5:11434")
    monkeypatch.setenv("OLLAMA_ALLOW_REMOTE", "1")
    OllamaProvider()  # no raise


def test_ollama_provider_fails_closed_on_malformed_urls(monkeypatch):
    # Previously, an empty-hostname or scheme-less URL would read as
    # loopback via the fall-through `host == ""` branch. Fail closed:
    # malformed + no opt-in → refuse to construct.
    from docgen.content.ollama import OllamaProvider
    for bad in [
        "URL:http://example.com:11434",  # parser differential
        "http:///",                       # no host
        "ftp://127.0.0.1:11434",          # unknown scheme
        "",                               # empty
        "not a url",                      # nonsense
    ]:
        monkeypatch.setenv("OLLAMA_URL", bad)
        monkeypatch.delenv("OLLAMA_ALLOW_REMOTE", raising=False)
        with pytest.raises(RuntimeError):
            OllamaProvider()


def test_ollama_provider_refuses_bad_port(monkeypatch):
    # A non-numeric port makes `.port` raise ValueError. The
    # consolidated parser catches it; the constructor must fail
    # closed rather than crashing with an uncaught exception that
    # could leak details.
    from docgen.content.ollama import OllamaProvider
    monkeypatch.setenv("OLLAMA_URL", "http://127.0.0.1:not-a-port")
    monkeypatch.delenv("OLLAMA_ALLOW_REMOTE", raising=False)
    with pytest.raises(RuntimeError):
        OllamaProvider()


def test_ollama_refusal_has_no_exception_chain(monkeypatch):
    # `raise ... from None` must suppress the __cause__ so default
    # tracebacks don't surface the raw ValueError (which may quote
    # parts of OLLAMA_URL).
    from docgen.content.ollama import OllamaProvider
    monkeypatch.setenv("OLLAMA_URL", "http://127.0.0.1:not-a-port")
    monkeypatch.delenv("OLLAMA_ALLOW_REMOTE", raising=False)
    with pytest.raises(RuntimeError) as exc:
        OllamaProvider()
    assert exc.value.__cause__ is None
    assert exc.value.__suppress_context__ is True


def test_ollama_error_message_strips_userinfo_and_path(monkeypatch):
    # If a remote URL is refused, the message must not echo userinfo
    # or a path/query — the raw value could carry a credential or
    # name an internal resource.
    from docgen.content.ollama import OllamaProvider
    monkeypatch.setenv("OLLAMA_URL", "http://alice:secret@internal.corp:9000/models?token=hunter2")
    monkeypatch.delenv("OLLAMA_ALLOW_REMOTE", raising=False)
    with pytest.raises(RuntimeError) as exc:
        OllamaProvider()
    msg = str(exc.value)
    assert "secret" not in msg
    assert "hunter2" not in msg
    assert "alice" not in msg
    assert "/models" not in msg


def test_build_provider_rules_is_deterministic():
    # Same input → same output. This matters because people will edit
    # the ask prompt repeatedly and shouldn't see drift.
    p1 = build_provider("rules")
    p2 = build_provider("rules")
    a = p1.draft("report", "ai", "professional")
    b = p2.draft("report", "ai", "professional")
    assert [s.body for s in a.sections] == [s.body for s in b.sections]
    assert [s.heading for s in a.sections] == [s.heading for s in b.sections]
