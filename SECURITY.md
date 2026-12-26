# Security Policy (`design-os-github-page`)

## Supported Versions

| Version | Supported |
| :--- | :--- |
| `1.x` / `main` | Yes |

## Security Model

- `design-os-github-page` executes locally with **zero external telemetry** (see [`PRIVACY.md`](PRIVACY.md)).
- Diagnostic commands (`/doctor` and `python3 scripts/self_check.py`) are strictly read-only verification checks.
- `scripts/verify-repo-delivery.py` reads the repositories you name. It runs their `scripts/self_check.py` only with `--run-self-check`, and stops it after 60 seconds.

## Reporting a Vulnerability

Please report suspected vulnerabilities via [GitHub Security Advisories](https://github.com/jangtrinh/design-os-github-page/security/advisories/new) rather than public issues. We acknowledge reports within 48 hours.
