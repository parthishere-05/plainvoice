# Security Policy

## Supported version

The latest code on the `main` branch is the supported version. Older snapshots and forks may not include current security fixes.

## Reporting a vulnerability

Please do not publish exploit details, API keys, sensitive logs, or draft content in a public issue.

If GitHub private vulnerability reporting is enabled for this repository, use the **Report a vulnerability** option on the repository's Security tab. Otherwise, contact the repository owner privately through GitHub and include:
- A concise description and impact.
- The affected commit or version.
- Reproduction steps that do not expose personal data.
- A suggested mitigation, if known.

There is no guaranteed response or remediation SLA. Please allow time for investigation before public disclosure.

## Public deployment

Plainvoice is deployed as a public Render web service. Render terminates HTTPS and forwards requests to the Python application. The application enforces exact Host/Origin checks, request-size limits, a health endpoint, bounded review concurrency and basic in-process request ceilings.

These in-process ceilings are not distributed abuse protection. The public app currently has no user accounts or per-user quotas. Do not treat it as a hardened multi-tenant service for confidential or regulated content.

## AI provider integration

The optional AI editorial agent sends the submitted draft to the Groq API when a visitor explicitly selects **AI review + edit**. The Groq API key is read from the server-side `GROQ_API_KEY` environment variable. It must never be committed to the repository, returned to the browser, written to logs, or pasted into public issues.

The application does not intentionally persist draft text or AI responses. The hosting provider and AI provider may process request data under their respective terms and retention policies. Do not submit confidential, personal, regulated or otherwise sensitive information.

## Data handling

Draft content is not written to application access logs. Avoid attaching real personal documents, API keys, provider responses containing personal data, or sensitive draft content to public bug reports.
