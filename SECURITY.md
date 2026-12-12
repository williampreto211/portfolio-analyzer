# Security Policy

## Supported versions
| Version | Supported |
|---------|-----------|
| 1.x.x   | ✅        |

## Reporting a vulnerability

If you discover a security issue, **please do NOT open a public GitHub issue.** Instead:

1. Email: `your.email@example.com` (replace with real address)
2. Subject prefix: `[SECURITY]`
3. Include: reproduction steps, affected versions, impact assessment, and (if possible) a suggested fix

You should receive an acknowledgement within 48 hours. We aim to publish a patched release within 14 days for confirmed vulnerabilities.

## Threat model

Portfolio Tracker is a **local-first single-user application**. It is NOT designed to:
- Be exposed to the public internet
- Be used multi-tenant
- Resist a malicious user with shell access to the host

The dashboard binds to `0.0.0.0:8501` so other devices on your LAN can access it. **Do not expose this port to the internet** — there is no authentication layer.

## What we consider vulnerabilities
- Leaking user data to external services without consent
- Path traversal allowing escape from `portfolios/<name>/`
- Arbitrary code execution via malicious CSV import
- XSS via untrusted ticker names or notes

## What we don't consider vulnerabilities
- "Yahoo Finance has my ticker symbols" (this is by design — required for prices)
- Anyone with shell access on your Mac can read your data (true of any local file)
- API keys stored in plaintext in `settings.json` (use OS-level disk encryption like FileVault)
- LAN-accessible dashboard with no auth (do not expose to WAN)
