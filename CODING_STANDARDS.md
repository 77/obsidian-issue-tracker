# Coding Standards

The checkable rules for this repository. `docs/adr/` holds the decisions behind them; where a rule here and an ADR disagree, the ADR wins and this file is the bug.

## File naming

Python files use `_`; every other tracked file and directory uses `-`.

- **`.py` files use `_`**, per PEP 8 module naming. This covers every Python file in the repo, including scripts that are only ever run as subprocesses: `scripts/build_skill_zip.py`, `scripts/demo_obsidian_issues.py`, `skills/setup-obsidian-issue-tracker/scripts/obsidian_issues.py`, `tests/support.py`, and the `tests/test_*.py` modules. This is an explicit project decision, not an oversight: the interpreter is the caller, so shell naming does not apply.
- **Every other tracked file and directory uses `-`**: `scripts/publish-release-asset.sh`, `.github/workflows/build-skill.yml`, `docs/agents/`, `skills/setup-obsidian-issue-tracker/`, `skills/setup-obsidian-issue-tracker/templates/issue-tracker-obsidian.md`.

Rationale: one separator per ecosystem, so a file's name says which tool reads it.

Check it mechanically:

```bash
git ls-files | tr '/' '\n' | grep '_' | grep -v '\.py$'   # must print nothing
```

Split each path into its components first: filtering whole path lines would let a `_`-named directory pass whenever everything inside it is a `.py` file.

`repo_slug` in `.obsidian-issues.json` is a configuration value, not a filename, and is exempt: it stays `obsidian_issue_tracker` because it names the Tracker Root, not a file.

## Python style

Shipped skill scripts are standard-library-only and single-file, per `docs/adr/0002-python-stdlib-single-file-cli.md`. The test suite may use third-party libraries. Read the ADR for the reasoning and the PyYAML/subset-parser split; it is not restated here.

## Tests

`python3 -m unittest discover -s tests` runs the acceptance suite. CI runs it on every push and pull request (`.github/workflows/tests.yml`, Python 3.12 and 3.13).

Test modules keep `_` for a mechanical reason as well as the naming rule: `unittest discover` derives the module name from the filename, and a hyphen makes that name unimportable. Discovery then collects zero tests without reporting an error, so the suite prints `NO TESTS RAN` and exits 5 on Python 3.12 and later (verified on 3.12 and 3.14) rather than failing on the file. A `test-*.py` file is a test that never runs.

## Domain vocabulary

`GLOSSARY.md` is the single source of truth for domain terms. Use its vocabulary in code, tests, issue titles, and docs; do not restate definitions here or drift to synonyms it avoids. See `docs/agents/domain.md`.

## Binding decisions

`docs/adr/` is the authority. A standard here must not contradict an ADR; if it does, surface the conflict rather than silently overriding it.

- `docs/adr/0001-real-tracker-over-obsidian-vault.md`
- `docs/adr/0002-python-stdlib-single-file-cli.md`
- `docs/adr/0003-state-in-frontmatter-properties.md`
- `docs/adr/0004-prefix-based-issue-ids.md`
- `docs/adr/0005-close-and-archive-are-distinct.md`
- `docs/adr/0006-no-shell-out-to-obsidian-cli.md`
- `docs/adr/0007-tracker-root-confinement.md`
