# Changelog (`design-os-github-page`)

All notable changes to `design-os-github-page` are documented in this file.

## Unreleased

### Changed
- Cover, flow, and social images were replaced with the re-rendered set.
- Privacy and the README now say the scaffolders make no network calls, and that `scripts/seo-aeo-geo-harness.py` can run `gh repo list` or send HEAD requests when you pass `--check-links`.
- The README hero and the How it works section use paired light and dark images. Social meta points at `docs/images/social-preview.png`.
- CI rejects an em dash or an en dash in `docs/`, `templates/`, and `README.md`.
- CI checks tag balance on every `docs/**/*.html` file, and the specs row says that.
- The root README says FREE and does not discuss a licence.
- Favicons come from the clay mark. The social image is a 1280 by 640 capture.
- Plates over 150 KB also ship as lossless WebP. Example pages use self-hosted Be Vietnam Pro and no longer load the Buy Me a Coffee widget.
- The GitHub Pages surface now uses the family default: dark monochrome, accent `#fca849`, self-hosted Be Vietnam Pro (400 / 600 / 800), and system mono for code.
- Plate images use the caption and alt text `design:os by Jang`.
- The live page no longer hotlinks a font CDN, shields.io status badges, or the Buy Me a Coffee widget.
- Mobile nav is one scrolling row. Spec tables stack on narrow screens. The "why" heading describes this engine on its own terms.
- The FAQ asks when the engine fits. The mobile nav shows that the link row scrolls. Spec copy only names what the page contains.
- In the dark scheme the line plates read as light drawings on the page. Public copy says FREE and does not name a licence.

### Fixed
- A new site no longer states anything about your tool that you did not pass in. Those places are blanks, `[[FILL: ...]]`, and the harness fails until they are filled in. The README template works the same way with its `{{TOKEN}}` names, checked by the harness and by `scripts/verify-repo-delivery.py`.
- `scripts/verify-repo-delivery.py` only reads the repositories you name. Pass `--run-self-check` to also run their `scripts/self_check.py`, for at most 60 seconds (`--self-check-timeout`).
- A repository named `owner.github.io` gets addresses at the root of its domain.
- A new site's menu and footer link only pages that the scaffolder creates, and the printed command that enables GitHub Pages uses a folder GitHub accepts.
- `scripts/self_check.py` rejects a manifest without a name and a marketplace without plugins.
- The scripts keep their exit code when the reader of their output stops early.
- Both scaffolders keep files that already exist. Pass `--force` to replace them.

## [1.0.0] - 2026-10-14

### Added
- Standardized **AI-Ready Repository Delivery Package** (`.claude-plugin`, `.codex-plugin`, `.agents/plugins`, `.factory-plugin`).
- Added `/doctor` diagnostic command (`commands/doctor.md`, `prompts/doctor.md`) and offline `scripts/self_check.py`.
- Added 12-Section Editorial `README.md`, `PRIVACY.md`, `docs/cookbook.md`, and 13-engine `DESIGN:OS` ecosystem cross-links.
