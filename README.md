# Plainvoice

[![CI](https://github.com/parthishere-05/plainvoice/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/parthishere-05/plainvoice/actions/workflows/tests.yml)
[![Live demo](https://img.shields.io/badge/demo-live-315d4b)](https://plainvoice-editor.onrender.com)

**Write clearly. Keep your voice.**

Plainvoice combines transparent editorial checks with an optional AI editing agent. It finds vague claims, generic phrases, familiar filler and repetitive patterns, then the AI editor can explain weaknesses and prepare a context-aware revision for you to inspect. Your facts and voice remain yours; revisions are never applied without your approval.

## Try it online

**[Open Plainvoice](https://plainvoice-editor.onrender.com)** — no account, installation or AI API key required for standard review.

1. Open the website and paste your draft into the editor. You can also select **Load sample** to try an example.
2. Select **Review draft** (or press Ctrl/⌘ + Enter).
3. Read each finding: its location, excerpt, explanation and revision question.
4. Edit your original document in your own words, using real examples and evidence.
5. Select **Copy review** if you want to keep the feedback.

### What can you review?

- Cover letters and internship applications
- Personal statements and statements of purpose
- Professional emails
- Project descriptions and portfolios
- Other professional or academic prose

### Example

Instead of relying on a broad claim such as “I have excellent problem-solving skills”, give the reader something specific to assess: what you built, what problem you faced and what changed. For example: “I built a sensor-based alert system that notified my phone when its laser beam was interrupted.” Use only details that are true for your experience.

### What Plainvoice does — and does not do

**It does:** provide a free deterministic review of generic wording, vague claims, repeated openings and transitions, uniform paragraph patterns, and numbers worth verifying. When the optional AI editor is configured, it can also explain weaknesses, recommend specific changes, and generate a complete suggested revision for you to inspect and apply.

**It does not:** verify factual claims, detect AI authorship, or guarantee any AI-detector outcome. AI suggestions can be wrong; the writer must verify all facts and decide whether to apply a revision. A finding is a prompt for human judgement, not proof that a sentence is wrong or AI-generated.

**Privacy:** The public website sends your draft to the hosted Plainvoice server over HTTPS. Rule-based review runs on that server. If you choose **AI review + edit**, the draft is also sent to Groq's API for model processing. The application does not save draft content or log request content. Hosting providers and the AI provider may process request data under their respective terms. Do not submit confidential, personal, regulated or otherwise sensitive information.

> Plainvoice is an editorial tool, not an AI detector or an AI-detector bypass. It cannot determine who wrote a document, and it does not promise any result from Turnitin, GPTZero, Pangram, Copyleaks, Originality, or similar services.

## Run the web editor

Python 3.10 or newer. No runtime dependencies.

```bash
git clone https://github.com/parthishere-05/plainvoice.git
cd plainvoice
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
python -m pip install -e .
plainvoice-web
```

Open **http://127.0.0.1:8000** in your browser. Local mode binds exclusively to the IPv4 loopback address (127.0.0.1); it does not provide LAN access. Use `--port 8001` to choose another local port. Paste a draft and select **Review draft**. The interface shows word, paragraph and sentence counts, rule-based findings, excerpts, and revision questions.

### Optional AI editorial agent

The rule-based review works without an AI key. To enable **AI review + edit**, configure a Groq API key on the server:

- `GROQ_API_KEY`: secret API key stored in the hosting provider's environment settings (never put it in frontend code or commit it).
- `GROQ_MODEL`: optional model override. The default is `openai/gpt-oss-20b`.

The AI endpoint returns structured editorial findings, priority actions, a full suggested revision, revision notes and facts the writer should verify. It uses Groq Structured Outputs with a JSON Schema, then validates the returned structure server-side. The revised draft is shown separately; it is never applied until the writer chooses **Use this version**.

The AI editor has a 30,000-character input limit, a per-process concurrency cap and a stricter in-process request ceiling. These are basic safeguards, not distributed abuse protection. AI usage may incur provider charges according to the account's plan and current pricing. Configure billing/limits with the provider before making the feature public.

For local development, set `GROQ_API_KEY` in your shell environment before starting `plainvoice-web`. For Render, add it under the service's Environment page and redeploy. Do not paste the key into issues, pull requests, source files or the browser.

### Public hosting

The same server can run behind a hosting provider such as Render. Configure the service with:

- Build command: `python -m pip install .`
- Start command: `plainvoice-web`
- Host: `0.0.0.0` (Render supplies the `PORT` environment variable)
- `PLAINVOICE_ALLOWED_HOSTS`: a comma-separated list of exact public hostnames, without schemes or paths (for example, `plainvoice-example.onrender.com`).

The server rejects unknown Host and Origin values, exposes `/healthz` for platform health checks, limits request size and review concurrency, and applies a conservative in-process request ceiling. That ceiling is shared by all visitors to one instance, resets on restart, and is not a substitute for a distributed rate limiter or edge-level abuse protection. Keep the public hostname allowlist exact; do not use wildcards.

**Privacy:** In public mode, draft text is transmitted over HTTPS to the hosted Plainvoice server for processing. The application does not save drafts or log request content. The hosting provider and network infrastructure may still process connection metadata. Do not paste confidential or regulated information into a public instance.

## CLI

```bash
plainvoice examples/sample-letter.md
plainvoice examples/sample-letter.md --format json
cat draft.txt | plainvoice -
```

The command prints findings with source line numbers, excerpts, why a passage deserves attention, and a question the writer can use to revise it. JSON output is intended for editors or other tools that want to render the review differently.

## Editorial approach

- Keep the writer's facts, position, uncertainty, and limitations.
- Prefer direct verbs and concrete evidence over inflated claims.
- Remove repeated assurances and stock transitions only when they add no information.
- Preserve technical terms, measurements, quotations, and proper names.
- Treat every rule as a prompt for human judgement, not a universal ban.
- Do not optimise prose for detector outcomes.

## Example finding

```text
Review familiar wording: I am passionate about
Location: line 3 · Priority: suggestion
Passage: I am passionate about building useful tools.
Why review it: This wording can be useful, but it often carries less information than the sentence around it.
Question to consider: Give the experience or question that sustains your interest.
```

This does **not** mean the sentence was written by AI. It means the writer might be able to say something more specific.

## Included skill

`skills/plainvoice-editor/SKILL.md` is an Agent Skills-style instruction file for assistants that support skill loading. It provides review, editing, and coaching modes for letters, applications, and emails. It is designed to preserve the writer's account and does not include a detector-evasion workflow. Install just this skill with:

```bash
npx skills add https://github.com/parthishere-05/plainvoice --skill plainvoice-editor
```

## Checks and limitations

The analyzer is deliberately rule-based and uses only Python's standard library. It is transparent, deterministic, and easy to audit, but it is not a grammar checker or semantic evaluator. It can miss context, flag harmless wording, and cannot assess whether a claim is true. A human must decide whether each suggestion is useful.

```bash
python -m unittest discover -s tests -v
```

The GitHub Actions workflow runs the suite on Python 3.10–3.12 and builds and installs a wheel to verify that the browser assets are included.

## Research and editorial references

The project borrows general editorial principles, not the text or distinctive style of the sources below.

- blader, [Humanizer](https://github.com/blader/humanizer) — preserve meaning and voice; diagnose before rewriting; avoid routine filler and formulaic structure. Licensed MIT; see the source repository for its terms.
- George Orwell, [Politics and the English Language](https://www.orwellfoundation.com/the-orwell-foundation/orwell/essays-and-other-%20works/politics-and-the-english-language/) — precision, plain wording, and resistance to stale phrases. Copyright status varies by jurisdiction; Plainvoice does not reproduce the essay.
- William Strunk Jr., [The Elements of Style (1920 edition)](https://www.gutenberg.org/ebooks/37134) — a historical public-domain reference for concise composition and removing needless words.
- Paul Graham, [Write Like You Talk](https://paulgraham.com/talk.html) (2015) — a useful test for whether formal prose has drifted too far from the writer's natural register; follow the writer and genre rather than forcing conversational language everywhere.
- Amazon, [Jeff Bezos' original 1997 letter to shareholders](https://www.aboutamazon.com/news/company-news/amazons-original-1997-letter-to-shareholders) — a primary-source example of tying claims to metrics, strategy, and explicit decisions in business correspondence.
- Stanford HAI, [AI-Detectors Biased Against Non-Native English Writers](https://hai.stanford.edu/news/ai-detectors-biased-against-non-native-english-writers) (2023) — evidence that detector outputs can be affected by language background and writing characteristics.
- Van Vlasselaer et al., [Who wrote this? Evaluating the reliability of AI detection tools in higher education](https://link.springer.com/article/10.1007/s40979-026-00226-w) (2026) — comparison of detector performance across human, AI, hybrid, and humanised academic texts.
- Sun, Liao & Ma, [Trusting AI to detect AI?](https://www.sciencedirect.com/science/article/pii/S0360131526000540) (2026) — systematic evaluation of detectors and the need for process-oriented assessment.
- El Attar et al., [A Systematic Analysis of Linguistic Features in AI-Generated Text Detection Across Domains and Models](https://arxiv.org/abs/2606.04177) (2026) — linguistic features can be context-dependent across models and writing domains.
- Turnitin, [Using the AI Writing Report](https://guides.turnitin.com/hc/en-us/articles/22774058814093-Using-the-AI-Writing-Report) — vendor documentation on qualifying text and limitations.
- Jabarian & Imas, [Artificial Writing and Automated Detection](https://www.nber.org/papers/w34223) (NBER Working Paper 34223, 2025) — compares detector false-positive and false-negative rates and argues that error tolerance should be made explicit.

Research findings are not a guarantee about every detector, genre, language, or individual document. See each source for its sample, methodology, date, and limitations.

## Contributing

Please include a failing test for each new rule. Rules should explain the editorial question, include a false-positive warning, and avoid making claims about authorship. Do not add rules whose stated purpose is to bypass an AI detector.

## License

MIT. See [LICENSE](LICENSE).
