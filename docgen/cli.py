"""CLI: `docgen list | render | serve`.

No network, no model: every byte in the output comes from your JSON.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional

from . import __version__, ask as ask_mod, render_docx, render_pptx, render_xlsx, spec, templates
from .content import build_provider


_FORMATS = {
    "docx": render_docx.render,
    "xlsx": render_xlsx.render,
    "pptx": render_pptx.render,
}


def _load_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SystemExit(f"error: {path} does not exist")
    except json.JSONDecodeError as err:
        raise SystemExit(f"error: {path} is not valid JSON ({err})")
    if not isinstance(data, dict):
        raise SystemExit("error: top-level JSON must be an object")
    return data


def cmd_list(_args: argparse.Namespace) -> int:
    print("Available templates:")
    for info in templates.REGISTRY.values():
        print(f"  {info.name:<16} {info.description}")
        if info.required_fields:
            print(f"  {'':<16} required: {', '.join(info.required_fields)}")
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    data_path = Path(args.data) if args.data else None
    data = _load_json(data_path) if data_path else {}

    if args.template:
        document = templates.build(args.template, data)
    else:
        if not data:
            raise SystemExit("error: provide --template or --data (or both)")
        document = spec.from_dict(data)

    out = Path(args.out)
    ext = out.suffix.lstrip(".").lower()
    if ext not in _FORMATS:
        raise SystemExit(
            f"error: unknown output format {ext!r}; use one of {', '.join(_FORMATS)} "
            "(by giving --out a matching extension)"
        )
    _FORMATS[ext](document, out)
    print(f"Wrote {out}")
    return 0


def cmd_ask(args: argparse.Namespace) -> int:
    prompt = " ".join(args.prompt).strip()
    if not prompt:
        raise SystemExit("error: ask needs a prompt. e.g. docgen ask \"slides on quantum computing\"")
    plan = ask_mod.parse(prompt)
    print(f"plan: template={plan.template} topic={plan.topic!r} style={plan.style} format={plan.output_format}")
    provider = build_provider(args.provider)
    print(f"provider: {provider.name}")
    document = templates.build_from_plan(plan, provider)
    out = Path(args.out) if args.out else Path(f"{plan.topic.replace(' ', '_')}.{plan.output_format}")
    ext = out.suffix.lstrip(".").lower() or plan.output_format
    if ext not in _FORMATS:
        raise SystemExit(f"error: unknown output format {ext!r}")
    _FORMATS[ext](document, out)
    print(f"Wrote {out}")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    from .server import serve

    serve(host=args.host, port=args.port, open_browser=not args.no_browser)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="docgen",
        description="Template-driven document generator. No AI API, no network — all content comes from your JSON.",
    )
    p.add_argument("--version", action="version", version=f"docgen {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list", help="list available templates").set_defaults(func=cmd_list)

    render = sub.add_parser("render", help="render a document to .docx / .xlsx / .pptx")
    render.add_argument("--template", "-t", help="template name (see `docgen list`)")
    render.add_argument("--data", "-d", help="JSON file with the template's data (or a raw DocSpec)")
    render.add_argument(
        "--out",
        "-o",
        required=True,
        help="output file; extension picks the format (.docx, .xlsx, .pptx)",
    )
    render.set_defaults(func=cmd_render)

    ask = sub.add_parser("ask", help="natural-language prompt \u2192 document")
    ask.add_argument("prompt", nargs="+", help="e.g. \"slides on quantum computing in creative style\"")
    ask.add_argument("--out", "-o", help="output path (extension picks format; default is auto)")
    ask.add_argument(
        "--provider",
        choices=["auto", "rules", "ollama"],
        default="auto",
        help="content provider. 'rules' is fully offline; 'ollama' uses a local daemon; 'auto' tries ollama, falls back to rules.",
    )
    ask.set_defaults(func=cmd_ask)

    serve = sub.add_parser("serve", help="start the local web UI")
    serve.add_argument("--host", default="127.0.0.1", help="bind host (default 127.0.0.1)")
    serve.add_argument("--port", type=int, default=8000, help="port (default 8000)")
    serve.add_argument("--no-browser", action="store_true", help="don't open a browser tab")
    serve.set_defaults(func=cmd_serve)

    return p


def main(argv: Optional[list] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
