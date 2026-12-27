from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from .analyzer import review_text


def render_markdown(report: dict[str, object], source: str) -> str:
    summary = report["summary"]
    issues = report["issues"]
    lines = [
        "# Plainvoice review",
        "",
        f"Document: {source}",
        f"Length: {summary['words']} words · {summary['paragraphs']} paragraphs · {summary['sentences']} sentences",
        f"Editorial findings: {summary['findings']}",
        "",
        "> This is a writing-quality review, not an AI detector. Findings are prompts for the writer to accept, reject, or adapt.",
        "",
    ]
    if not issues:
        lines.extend(["No rule-based review prompts were triggered.", ""])
    for index, issue in enumerate(issues, start=1):
        lines.extend([
            f"## {index}. {issue['label']}",
            f"- Location: line {issue['line']} · Priority: {issue['level']}",
            f"- Passage: {issue['excerpt']}",
            f"- Why review it: {issue['why_it_matters']}",
            f"- Question to consider: {issue['revision_prompt']}",
            "",
        ])
    lines.extend(["## Limitations", ""])
    lines.extend(f"- {item}" for item in report["limitations"])
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="plainvoice",
        description="Review prose for clarity, evidence, repetition, and editorial habits. Not an AI detector.",
    )
    parser.add_argument("file", help="Text or Markdown file to review; use - to read stdin")
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown")
    args = parser.parse_args()

    try:
        if args.file == "-":
            source = "stdin"
            content = sys.stdin.read()
        else:
            path = Path(args.file)
            source = str(path)
            content = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        print(f"plainvoice: cannot read input: {exc}", file=sys.stderr)
        return 2

    report = review_text(content)
    rendered = json.dumps(report, indent=2, ensure_ascii=False) if args.format == "json" else render_markdown(report, source)
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
