---
name: design-os-github-page
description: "Use when working with DESIGN:OS GitHub Pages Engine: zero-dependency 9-tier GitHub Pages scaffolder, AI-Ready repository delivery generator, and 10-gate SEO / AEO / GEO verification harness."
---

# DESIGN:OS GitHub Pages Engine (`design-os-github-page`)

Turn a public repository, developer profile, or organization into an editorial GitHub Pages site with JSON-LD, `llms.txt`, agent plugin manifests, and a 12-section `README.md`.

## When to Use

Activate this skill when the user asks to:
- `"Scaffold a 9-tier editorial GitHub Pages site in docs/ with JSON-LD SoftwareSourceCode + FAQPage schemas and llms.txt."`
- `"Upgrade this repository to the DESIGN:OS 12-section AI-Ready README and generate all plugin manifests and /doctor checks."`
- `"Run the 10-gate SEO, AEO, and GEO verification harness across our ecosystem and fix any missing canonical or OG tags."`

## Progressive Disclosure Routing (`What loads when`)

1. **Always Loaded**: `skills/design-os-github-page/SKILL.md` (this router — keeps context lean).
2. **On Demand — Prompt Recipes**: Load `docs/cookbook.md` when selecting multi-step workflows or copy-paste prompt templates.
3. **On Demand — Diagnostics**: Load `commands/doctor.md` or run `python3 scripts/self_check.py` when verifying installation or troubleshooting.
4. **On Demand — Ecosystem Discovery**: Load `llms.txt` when cross-referencing companion `DESIGN:OS` engines.

## Core Execution Workflow

1. **Inspect Context**: Read the target repository or workspace constraints before mutating files.
2. **Execute Deterministically**: Run `python3 scripts/verify-repo-delivery.py . && python3 scripts/seo-aeo-geo-harness.py` or `python3 scripts/scaffold-repo-delivery.py --repo-root .` rather than guessing outputs freehand.
   - Both scaffolders keep files that already exist and list them. Run with `--dry-run` first, then read the `kept` lines.
   - A new site has blanks, `[[FILL: ...]]`, wherever the page would say something about the tool. Fill each one from the repository itself, or ask the user. Never guess. The harness stays red until none is left.
   - Replace an existing `README.md` only when the user asks for it: `--write-readme`. `--force` replaces every generated file; ask first.
   - `scaffold-repo-delivery.py` has content for the 13 `DESIGN:OS` repositories only. For any other repository, start from `templates/repository-readme.template.md`.
   - `verify-repo-delivery.py` only reads files. `--run-self-check` also runs `scripts/self_check.py` from the target repository, so pass it only for a repository whose code the user trusts. Without it the report says the self-check was not run; do not report it as passed.
   - The harness reports the five site gates as `NOT RUN` when there is no `docs/index.html` or `site/index.html`. Do not report that as a pass.
3. **Verify Quality Gates**: Run `python3 scripts/self_check.py` and confirm zero errors before reporting completion.

## Quality Bar & Anti-Scope

### It's working if...
- `python3 scripts/self_check.py` exits `0`.
- Outputs match the `DESIGN:OS` 2:1 axonometric B&W art direction and deterministic verification gates.
- Execution remains 100% local with zero external telemetry (`PRIVACY.md`).

### When NOT to use
- Dynamic multi-tenant web applications requiring server-side databases or authenticated user sessions.
- Private internal scratchpads that should never be indexed by search engines or AI answer engines.
- Heavy interactive 3D/video showcases where a dedicated runtime (`design-os-svg-animation` or `design-os-3d-blender`) is needed.
