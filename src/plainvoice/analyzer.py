"""Conservative prose-quality checks. These rules do not infer authorship."""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass
import re
import statistics
from typing import Iterable


@dataclass(frozen=True)
class Issue:
    code: str
    label: str
    level: str
    line: int
    excerpt: str
    why_it_matters: str
    revision_prompt: str

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True)
class Paragraph:
    text: str
    line: int


STOCK_PHRASES = (
    ("in today's fast-paced world", "Name the actual situation or remove the broad opening."),
    ("plays a crucial role", "Replace the abstract importance claim with its specific function."),
    ("leverage", "Consider a direct verb such as use, apply, connect, or build."),
    ("delve into", "Use a direct verb such as examine, test, or investigate."),
    ("seamlessly", "Describe what works together and any trade-offs or failure cases."),
    ("transformative", "Explain what changed, for whom, and how you know."),
    ("I am passionate about", "Give the experience or question that sustains your interest."),
    ("I am excited about the opportunity", "Name the specific work or problem that interests you."),
    ("make a meaningful impact", "Specify the intended outcome and who benefits."),
    ("it is important to note that", "State the detail directly if it matters."),
)
ABSTRACT_SELF_CLAIMS = (
    ("hardworking", "Describe a task you stayed with when it became difficult."),
    ("detail-oriented", "Give an example of a discrepancy or defect you caught."),
    ("fast learner", "Name the unfamiliar tool, how you learned it, and what you delivered."),
    ("team player", "Describe a concrete contribution made with other people."),
    ("strong problem-solving skills", "Describe the problem, investigation, and fix."),
)
VAGUE_APPLICATION_CLAIMS = (
    ("confidence in my ability to grow", "What have you already done that shows how you respond to a difficult learning curve? Give one specific example."),
    ("opportunity to demonstrate", "Replace the promise to demonstrate your ability with one piece of evidence: a component you built, a decision you made, or a problem you solved."),
    ("curiosity, persistence and accountability", "Choose one of these qualities and show it through a specific action, obstacle, or responsibility rather than listing positive traits."),
    ("how far I can develop", "Name the skill or responsibility you want to develop and what you have already done to prepare for it."),
    ("real problem, guidance and responsibility", "Be specific about the kind of problem or responsibility you are prepared to take on. Avoid relying on broad motivational phrasing."),
)
TRANSITIONS = ("furthermore", "moreover", "additionally", "consequently", "therefore", "ultimately", "overall")

_SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9])")
_WORD = re.compile(r"[A-Za-z0-9]+(?:['’][A-Za-z0-9]+)?")
_NUMBER = re.compile(r"(?<!\w)(?:\d+(?:\.\d+)?%?|₹\s?\d[\d,]*(?:\.\d+)?|\$\s?\d[\d,]*(?:\.\d+)?)(?!\w)")


def _clean_line(line: str) -> str:
    line = re.sub(r"^\s{0,3}#{1,6}\s+", "", line)
    line = re.sub(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)", "", line)
    line = re.sub(r"^\s*>\s?", "", line)
    return line.strip()


def extract_paragraphs(text: str) -> list[Paragraph]:
    """Extract prose paragraphs, ignoring fenced code, tables, and blank lines."""
    paragraphs: list[Paragraph] = []
    current: list[str] = []
    start_line = 1
    in_code = False

    def flush() -> None:
        nonlocal current
        content = " ".join(part for part in current if part).strip()
        if content:
            paragraphs.append(Paragraph(content, start_line))
        current = []

    for line_number, raw in enumerate(text.splitlines(), start=1):
        if raw.strip().startswith(chr(96) * 3) or raw.strip().startswith("~~~"):
            flush()
            in_code = not in_code
            continue
        if in_code:
            continue
        if not raw.strip() or raw.lstrip().startswith("|") or raw.lstrip().startswith("---"):
            flush()
            continue
        if re.match(r"^\s{0,3}#{1,6}\s+", raw):
            flush()
            continue
        if not current:
            start_line = line_number
        current.append(_clean_line(raw))
    flush()
    return paragraphs


def split_sentences(text: str) -> list[str]:
    """A lightweight sentence splitter; not a linguistic parser."""
    return [part.strip() for part in _SENTENCE_BOUNDARY.split(text.strip()) if part.strip()]


def _excerpt(text: str, limit: int = 180) -> str:
    compact = re.sub(r"\s+", " ", text).strip()
    return compact if len(compact) <= limit else compact[: limit - 1].rstrip() + "…"


def _line_for_phrase(paragraphs: Iterable[Paragraph], phrase: str) -> tuple[int, str] | None:
    for paragraph in paragraphs:
        if re.search(re.escape(phrase), paragraph.text, flags=re.IGNORECASE):
            return paragraph.line, _excerpt(paragraph.text)
    return None


def _coefficient_of_variation(values: list[float]) -> float:
    if len(values) < 2:
        return 1.0
    mean = statistics.mean(values)
    return statistics.pstdev(values) / mean if mean else 0.0


_MEASUREMENT_UNITS = re.compile(
    r"\b(?:ms|msec|milliseconds?|sec|secs|seconds?|mins?|minutes?|hours?|"
    r"days?|weeks?|months?|years?|mb|gb|kb|tb|fps|hz|khz|mhz|ghz|"
    r"requests?|users?|projects?|tests?|samples?|recordings?|meetings?|"
    r"components?|datasets?|percent|%)\b",
    flags=re.IGNORECASE,
)
_MEASUREMENT_CONTEXT = re.compile(
    r"\b(?:latency|response time|processing time|runtime|duration|throughput|"
    r"accuracy|precision|recall|error rate|success rate|reduced|increased|"
    r"improved|decreased|dropped|rose|fell|grew|took|completed|processed|"
    r"handled|from|to|before|after|within|under|over)\b",
    flags=re.IGNORECASE,
)


def _is_verifiable_number(paragraph: str, match: re.Match[str]) -> bool:
    """Ignore bare calendar years; prompt on quantities that appear measurable."""
    value = match.group(0)
    if re.fullmatch(r"(?:19|20)\d{2}", value):
        return False

    start, end = match.span()
    context = paragraph[max(0, start - 48):min(len(paragraph), end + 48)]
    if value.endswith("%") or value.startswith(("₹", "$")):
        return True
    if _MEASUREMENT_UNITS.search(context):
        return True
    return bool(_MEASUREMENT_CONTEXT.search(context))


def _measurement_excerpt(paragraph: str, match: re.Match[str]) -> str:
    """Show the sentence containing the quantity, rather than the whole paragraph."""
    for sentence in split_sentences(paragraph):
        if match.group(0) in sentence:
            return _excerpt(sentence)
    return _excerpt(paragraph)


def review_text(text: str) -> dict[str, object]:
    """Return editorial prompts, not an authorship or detector score."""
    paragraphs = extract_paragraphs(text)
    prose_text = "\n".join(paragraph.text for paragraph in paragraphs)
    sentences = [sentence for paragraph in paragraphs for sentence in split_sentences(paragraph.text)]
    word_count = len(_WORD.findall(prose_text))
    issues: list[Issue] = []

    if not paragraphs:
        return {"summary": {"words": 0, "paragraphs": 0, "sentences": 0, "findings": 0},
                "issues": [], "limitations": _limitations()}

    for phrase, prompt in STOCK_PHRASES:
        found = _line_for_phrase(paragraphs, phrase)
        if found:
            line, excerpt = found
            issues.append(Issue("stock_phrase", f"Review familiar wording: {phrase}", "suggestion",
                                line, excerpt,
                                "This phrase can be appropriate, but it may carry less information than the surrounding sentence. It says nothing reliable about authorship.",
                                prompt))

    for phrase, prompt in ABSTRACT_SELF_CLAIMS:
        found = _line_for_phrase(paragraphs, phrase)
        if found:
            line, excerpt = found
            issues.append(Issue("unsupported_self_claim", f"Support the claim: {phrase}", "review",
                                line, excerpt,
                                "A reader cannot assess a personal quality from the label alone. An example makes the claim more useful.",
                                prompt))

    for phrase, prompt in VAGUE_APPLICATION_CLAIMS:
        found = _line_for_phrase(paragraphs, phrase)
        if found:
            line, excerpt = found
            issues.append(Issue("vague_application_claim", f"Make this application claim specific: {phrase}", "suggestion",
                                line, excerpt,
                                "This wording expresses motivation or confidence, but it does not yet show the reader what you have done or what you can contribute. Keep it if it reflects your intent; strengthen it with concrete evidence.",
                                prompt))

    openings = []
    for paragraph in paragraphs:
        tokens = [word.lower() for word in _WORD.findall(paragraph.text)]
        if len(tokens) >= 3:
            openings.append((" ".join(tokens[:2]), paragraph.line, paragraph.text))
    counts = Counter(item[0] for item in openings)
    for opening, count in counts.items():
        if count >= 3:
            matches = [item for item in openings if item[0] == opening]
            first = matches[0]
            display_opening = " ".join(_WORD.findall(first[2])[:2])
            examples = "; ".join(
                f"line {line}: {_excerpt(paragraph, 72)}"
                for _, line, paragraph in matches[:4]
            )
            issues.append(Issue(
                "repeated_paragraph_opening",
                f"Repeated paragraph opening: “{display_opening}” ({count} paragraphs)",
                "suggestion",
                first[1],
                _excerpt(examples),
                "Several paragraphs share the same first two words. This may be deliberate, but checking the openings together can reveal a repetitive rhythm.",
                "Compare the listed openings. Keep repetition when it creates emphasis or a clear sequence; otherwise vary the sentence structure where it improves flow."
            ))

    lower_prose = prose_text.lower()
    for transition in TRANSITIONS:
        if len(re.findall(r"\b" + re.escape(transition) + r"\b", lower_prose)) >= 3:
            found = _line_for_phrase(paragraphs, transition)
            if found:
                issues.append(Issue("repeated_transition", f"Repeated transition: {transition}",
                                    "suggestion", found[0], found[1],
                                    "Several formal signposts in a short piece can make the argument feel over-assembled.",
                                    "Keep transitions that show a real relationship between ideas; remove announcements that merely introduce another paragraph."))

    paragraph_sentence_counts = [len(split_sentences(p.text)) for p in paragraphs]
    if len(paragraph_sentence_counts) >= 4 and len(set(paragraph_sentence_counts)) == 1:
        p = paragraphs[0]
        issues.append(Issue("uniform_paragraph_shape", "Every prose paragraph has the same sentence count",
                            "suggestion", p.line, _excerpt(p.text),
                            "A repeated paragraph shape can make pacing feel overly regular, though it may suit formal writing.",
                            "Give complex points room and let simple points remain short. Do not vary paragraph length merely for variety."))

    for paragraph in paragraphs:
        number_matches = [
            match for match in _NUMBER.finditer(paragraph.text)
            if _is_verifiable_number(paragraph.text, match)
        ]
        if number_matches:
            match = number_matches[0]
            issues.append(Issue(
                "verify_quantified_claim",
                f"Verify the quantified claim: {match.group(0)}",
                "review",
                paragraph.line,
                _measurement_excerpt(paragraph.text, match),
                "This looks like a measurable quantity or performance claim. Keep its context, timeframe, baseline, and your contribution clear.",
                "Can you explain how this quantity was measured, what it compares, and where the evidence came from?"
            ))

    lengths = [len(_WORD.findall(sentence)) for sentence in sentences]
    if len(lengths) >= 8 and _coefficient_of_variation([float(x) for x in lengths]) < 0.22:
        p = paragraphs[0]
        issues.append(Issue("narrow_sentence_length_range", "Sentence lengths are unusually similar",
                            "suggestion", p.line, _excerpt(p.text),
                            "A narrow range can make prose feel monotonous. It is not evidence of AI authorship.",
                            "Read the passage aloud. Let sentence length follow the reasoning, not an artificial variation rule."))

    issues.sort(key=lambda item: (item.line, item.code))
    return {"summary": {"words": word_count, "paragraphs": len(paragraphs),
                        "sentences": len(sentences), "findings": len(issues)},
            "issues": [issue.to_dict() for issue in issues], "limitations": _limitations()}


def _limitations() -> list[str]:
    return [
        "Plainvoice does not determine whether text was written by a person or an AI system.",
        "A finding is an editorial question, not a diagnosis. A phrase or pattern can be appropriate in context.",
        "The checks are intentionally simple and may miss context, irony, genre conventions, and individual voice.",
        "No detector score, evasion target, or guarantee of authorship classification is produced.",
        "The writer is responsible for checking facts, quotations, permissions, and disclosure requirements.",
    ]
