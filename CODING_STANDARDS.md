# Coding Standards

The checkable rules for this repository. Where a rule here and an ADR in `docs/adr/` disagree, the ADR wins and this file is the bug.

## File naming

Python files use `_`; every other tracked file and directory uses `-`.

- **`.py` files use `_`**, per PEP 8 module naming. This covers every Python file in the repo, including scripts that are only ever run as subprocesses: `scripts/build_skill_zip.py`, `scripts/demo_obsidian_issues.py`, `skills/setup-obsidian-issue-tracker/scripts/obsidian_issues.py`, `tests/support.py`, and the `tests/test_*.py` modules. This is an explicit project decision, not an oversight: the interpreter is the caller, so shell naming does not apply.
- **Every other tracked file and directory uses `-`**: `scripts/publish-release-asset.sh`, `.github/workflows/build-skill.yml`, `docs/agents/`, `skills/setup-obsidian-issue-tracker/`, `skills/setup-obsidian-issue-tracker/templates/issue-tracker-obsidian.md`.

Rationale: one separator per ecosystem, so a file's name says which tool reads it.

Check it mechanically:

```bash
git ls-files | tr '/' '\n' | grep '_' | grep -v '\.py$' | grep -vx 'CODING_STANDARDS.md'   # must print nothing
```

Split each path into its components first: filtering whole path lines would let a `_`-named directory pass whenever everything inside it is a `.py` file.

The rule is mechanical for test modules as well as stylistic: `unittest discover` derives the module name from the filename, and a hyphen makes that name unimportable, so a `test-*.py` file is a test that never runs.

Two names are exempt:

- `CODING_STANDARDS.md` keeps its underscores because the `code-review` skill looks for that exact filename. Renaming it would stop these standards being checked.
- `repo_slug` in `.obsidian-issues.json` is a configuration value, not a filename.
