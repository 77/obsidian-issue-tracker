## Agent skills

### Issue tracker

Issues live in an Obsidian vault and are reached only through the `obsidian-issues` CLI: `python3 skills/setup-obsidian-issue-tracker/scripts/obsidian_issues.py <command>`. Do not open, glob, grep, or edit tracker files directly. See `docs/agents/issue-tracker.md`.

### Triage labels

Five canonical roles mapped to `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.

### Coding standards

Python files use `_`; every other tracked file and directory uses `-`. Shipped skill scripts stay stdlib-only and single-file. See `CODING_STANDARDS.md`.

### Tests

`python3 -m unittest discover -s tests` runs the acceptance suite (~40s). CI runs it on every push and PR.
