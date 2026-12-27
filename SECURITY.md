# Security Policy

## Supported version

The latest code on the `main` branch is the supported version. Older snapshots and forks may not include current security fixes.

## Reporting a vulnerability

Please do not publish exploit details, sensitive logs, or draft content in a public issue.

If GitHub private vulnerability reporting is enabled for this repository, use the **Report a vulnerability** option on the repository's Security tab. Otherwise, contact the repository owner privately through GitHub and include:
- A concise description and impact.
- The affected commit or version.
- Reproduction steps that do not expose personal data.
- A suggested mitigation, if known.

There is no guaranteed response or remediation SLA. Please allow time for investigation before public disclosure.

## Deployment boundary

Plainvoice's built-in web server is a local development/editor process. It binds to `127.0.0.1`, applies local Host/Origin checks, and is not designed to be exposed directly to the internet or a shared network.

A public service requires a separate production architecture, including authentication, TLS termination, request and concurrency limits, abuse protection, privacy and retention controls, monitoring, and an incident-response process. Do not use the built-in server as a public production server.

## Data handling

The current local editor does not intentionally persist draft text or send it to an external AI service. Avoid attaching real personal documents or sensitive draft content to public bug reports.
