# The tracker is a single-file Python 3 CLI on the standard library, with PyYAML used when present

`obsidian-issues` ships as one `skills/setup-obsidian-issue-tracker/scripts/obsidian_issues.py` run by `python3`, importing nothing outside the standard library. Frontmatter is parsed with PyYAML when it is importable and with a vendored subset parser otherwise, selectable via `OBSIDIAN_ISSUES_PARSER=pyyaml|subset` so both paths stay tested. Python is the one interpreter a development machine can be assumed to have; Node is not, and the tool has to work anywhere an agent harness runs without an install step.

## Considered Options

- **TypeScript on Node, `npx`-able**: shares a language with the future Obsidian plugin. Rejected because it makes Node a prerequisite for a tool meant to be copied into a skill folder and run.
- **Go or Rust single binary**: no runtime prerequisite at all, but a build step per platform and no shared code with the plugin.
- **Requiring PyYAML**: real YAML everywhere, at the cost of a dependency the user must install.
- **Subset parser only**: no dependency, but hand-rolled YAML for every vault.

## Consequences

The subset parser only has to handle what the CLI emits plus ordinary hand edits: scalars, quoted strings, inline and block lists, and dates. A note whose frontmatter it cannot parse fails loudly rather than being guessed at. Anything needing real YAML semantics is a reason to have PyYAML installed, not a reason to grow the parser.

The standard-library-only constraint applies to the scripts shipped in the released skill, not to this repository's test suite, which may use third-party Python libraries when they earn their place.
