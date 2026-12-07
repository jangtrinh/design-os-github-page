# Privacy Policy (`design-os-github-page`)

`design-os-github-page` (`DESIGN:OS GitHub Pages Engine`) is a local-first engineering tool and AI agent skill in the **DESIGN:OS** ecosystem. It is FREE.

## Zero Telemetry Guarantee

- **Scaffolders stay on your machine**: `scripts/scaffold-repo-pages.py` and `scripts/scaffold-repo-delivery.py` write files locally and make no network calls. They do not phone home, collect analytics, or send your source, prompts, or generated files to a server. `scripts/seo-aeo-geo-harness.py` can run `gh repo list`. If you pass `--check-links`, that script sends a HEAD request to each link it checks.
- **No third-party tracking**: There are no embedded telemetry beacons, crash reporters, or usage trackers in `skills/`, `scripts/`, or plugin manifests.
- **Local builds**: File reads and scaffolder builds happen in your workspace, under your AI coding agent's permissions.
- **Auditable source**: Every script and prompt in this repository is plain-text Markdown, Python, or JavaScript/Swift. They run on your machine.

## Contact

For privacy or security questions, see [`SECURITY.md`](SECURITY.md) or open an issue on [`jangtrinh/design-os-github-page`](https://github.com/jangtrinh/design-os-github-page).
