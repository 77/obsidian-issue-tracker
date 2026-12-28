#!/usr/bin/env python3
"""obsidian-issues: a confined issue tracker whose storage is a folder in an Obsidian vault.

Every path the CLI touches is resolved through `resolve_within`, which refuses
anything that leaves the tracker root. Commands are registered in `COMMANDS` and
receive a `Context` whose only path constructor is that chokepoint, so a new
command inherits confinement instead of reimplementing it.

Standard library only. PyYAML is never imported at module import time; the
frontmatter parser is selected through `select_parser` so a later ticket can
register a PyYAML-backed implementation beside the built-in subset parser.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

PROGRAM = "obsidian-issues"

CONFIG_FILENAME = ".obsidian-issues.json"
LOCAL_CONFIG_FILENAME = ".obsidian-issues.local.json"
VAULT_ENV = "OBSIDIAN_ISSUES_VAULT"
PARSER_ENV = "OBSIDIAN_ISSUES_PARSER"

INDEX_NOTE_FILENAME = "index.md"
ISSUES_DIRNAME = "issues"
ARCHIVE_DIRNAME = "archive"
OUT_OF_SCOPE_DIRNAME = "out-of-scope"
BOARD_BASENAME = "board.base"
ISSUES_BASENAME = "issues.base"

EXIT_OK = 0
EXIT_NOT_FOUND = 1
EXIT_REFUSED = 2


class TrackerError(Exception):
    """A refusal the caller can act on. Message goes to stderr, exit is non-zero."""

    exit_code = EXIT_REFUSED


class NotFoundError(TrackerError):
    exit_code = EXIT_NOT_FOUND


class FrontmatterError(TrackerError):
    """A note whose frontmatter cannot be read. Fails loudly rather than guessing."""


# --------------------------------------------------------------------------
# Confinement: the single path-resolution chokepoint.
# --------------------------------------------------------------------------


def resolve_within(root, candidate):
    """Resolve `candidate` against `root` and refuse anything that leaves it.

    This is the only function in the program that turns a caller-supplied string
    into a filesystem path. Absolute paths, `..` traversal, and symlinks that
    resolve outside the root are all refused before any I/O happens.
    """
    if not isinstance(candidate, str) or not candidate.strip():
        raise TrackerError("refusing an empty path")

    raw = Path(candidate)
    if raw.is_absolute():
        raise TrackerError(
            "refusing absolute path %r: paths are resolved inside the tracker root"
            % candidate
        )
    if any(part == ".." for part in raw.parts):
        raise TrackerError(
            "refusing path %r: '..' traversal is not allowed" % candidate
        )

    resolved_root = Path(root).resolve()
    target = (resolved_root / raw).resolve()
    if target != resolved_root and resolved_root not in target.parents:
        raise TrackerError(
            "refusing path %r: resolves outside the tracker root" % candidate
        )
    return target


# --------------------------------------------------------------------------
# Frontmatter: a subset parser behind a swappable seam.
# --------------------------------------------------------------------------


def split_frontmatter(text):
    """Return (frontmatter_text, body_text). Raises if the block is unterminated."""
    if not text.startswith("---"):
        return None, text
    lines = text.splitlines(keepends=True)
    if lines[0].strip() != "---":
        return None, text
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            return "".join(lines[1:index]), "".join(lines[index + 1 :])
    raise FrontmatterError("unterminated frontmatter block")


def _parse_scalar(token):
    token = token.strip()
    if token == "":
        return None
    if len(token) >= 2 and token[0] == '"' and token[-1] == '"':
        return token[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    if len(token) >= 2 and token[0] == "'" and token[-1] == "'":
        return token[1:-1].replace("''", "'")
    if token.startswith("[") and token.endswith("]"):
        inner = token[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(part) for part in _split_inline(inner)]
    lowered = token.lower()
    if lowered in ("true", "yes"):
        return True
    if lowered in ("false", "no"):
        return False
    if lowered in ("null", "~"):
        return None
    try:
        return int(token)
    except ValueError:
        pass
    try:
        return float(token)
    except ValueError:
        pass
    return token


def _split_inline(inner):
    parts = []
    current = []
    quote = None
    for char in inner:
        if quote:
            current.append(char)
            if char == quote:
                quote = None
            continue
        if char in ("'", '"'):
            quote = char
            current.append(char)
            continue
        if char == ",":
            parts.append("".join(current))
            current = []
            continue
        current.append(char)
    parts.append("".join(current))
    return [part for part in (p.strip() for p in parts) if part != ""]


class SubsetFrontmatter:
    """Scalars, quoted strings, inline lists, and block lists. Nothing else."""

    name = "subset"

    def loads(self, text):
        block, _body = split_frontmatter(text)
        if block is None:
            return {}
        data = {}
        pending_key = None
        for line in block.splitlines():
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            stripped = line.strip()
            if stripped.startswith("- ") or stripped == "-":
                if pending_key is None:
                    raise FrontmatterError(
                        "list item without a key in frontmatter: %r" % line
                    )
                data.setdefault(pending_key, [])
                if not isinstance(data[pending_key], list):
                    data[pending_key] = []
                data[pending_key].append(_parse_scalar(stripped[1:]))
                continue
            if ":" not in stripped:
                raise FrontmatterError(
                    "cannot parse frontmatter line: %r" % line
                )
            key, _, value = stripped.partition(":")
            key = key.strip()
            if not key:
                raise FrontmatterError(
                    "cannot parse frontmatter line: %r" % line
                )
            if value.strip() == "":
                pending_key = key
                data[key] = None
            else:
                pending_key = None
                data[key] = _parse_scalar(value)
        return data

    def dumps(self, mapping):
        lines = []
        for key, value in mapping.items():
            if isinstance(value, (list, tuple)):
                if not value:
                    lines.append("%s: []" % key)
                else:
                    lines.append("%s:" % key)
                    for item in value:
                        lines.append("  - %s" % _format_scalar(item))
            else:
                lines.append("%s: %s" % (key, _format_scalar(value)))
        return "\n".join(lines) + "\n"


def _format_scalar(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value)
    needs_quotes = (
        text == ""
        or text != text.strip()
        or ": " in text
        or text.endswith(":")
        or " #" in text
        or text[0] in "-?:,[]{}#&*!|>'\"%@`"
        or text.lower() in ("true", "false", "yes", "no", "null", "~")
    )
    if needs_quotes:
        return '"%s"' % text.replace("\\", "\\\\").replace('"', '\\"')
    return text


PARSERS = {SubsetFrontmatter.name: SubsetFrontmatter}


def select_parser():
    """Pick the frontmatter parser. Ticket 07 registers the PyYAML implementation."""
    requested = os.environ.get(PARSER_ENV, "").strip()
    if not requested:
        return SubsetFrontmatter()
    if requested not in PARSERS:
        raise TrackerError(
            "unknown %s value %r; known parsers: %s"
            % (PARSER_ENV, requested, ", ".join(sorted(PARSERS)))
        )
    return PARSERS[requested]()


# --------------------------------------------------------------------------
# Configuration.
# --------------------------------------------------------------------------


def read_json_file(path, label):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise NotFoundError("%s not found at %s" % (label, path))
    except json.JSONDecodeError as error:
        raise TrackerError("%s at %s is not valid JSON: %s" % (label, path, error))


def load_committed_config(repo_root):
    path = Path(repo_root) / CONFIG_FILENAME
    config = read_json_file(path, "tracker config")
    if not isinstance(config, dict):
        raise TrackerError("tracker config at %s must be a JSON object" % path)
    tracker_root = config.get("tracker_root")
    if not isinstance(tracker_root, str) or not tracker_root.strip():
        raise TrackerError(
            "tracker config at %s must record a non-empty 'tracker_root'" % path
        )
    return config


def resolve_vault(repo_root, explicit=None):
    """Vault location: explicit flag, then OBSIDIAN_ISSUES_VAULT, then the local override."""
    if explicit:
        return Path(explicit).expanduser().resolve()

    from_env = os.environ.get(VAULT_ENV, "").strip()
    if from_env:
        return Path(from_env).expanduser().resolve()

    local_path = Path(repo_root) / LOCAL_CONFIG_FILENAME
    if local_path.is_file():
        local = read_json_file(local_path, "machine-local override")
        if not isinstance(local, dict):
            raise TrackerError(
                "machine-local override at %s must be a JSON object" % local_path
            )
        vault = local.get("vault")
        if isinstance(vault, str) and vault.strip():
            return Path(vault).expanduser().resolve()

    raise NotFoundError(
        "no vault location: set %s or record 'vault' in %s"
        % (VAULT_ENV, LOCAL_CONFIG_FILENAME)
    )


def resolve_tracker_root(repo_root, explicit_vault=None):
    """Resolve the tracker root once, and refuse one that is the vault root."""
    config = load_committed_config(repo_root)
    vault = resolve_vault(repo_root, explicit_vault)
    if not vault.is_dir():
        raise NotFoundError("vault %s is not a directory" % vault)
    tracker_root = resolve_within(vault, config["tracker_root"])
    if tracker_root == vault:
        raise TrackerError(
            "refusing a tracker root that resolves to the vault root (%s); "
            "the tracker must be confined to a folder inside the vault" % vault
        )
    return vault, tracker_root, config


# --------------------------------------------------------------------------
# Context handed to every command.
# --------------------------------------------------------------------------


class Context:
    """Everything a command may touch. Paths come only from `resolve`."""

    def __init__(self, repo_root, vault, tracker_root, config, parser):
        self.repo_root = Path(repo_root)
        self.vault = Path(vault) if vault is not None else None
        self.tracker_root = Path(tracker_root) if tracker_root is not None else None
        self.config = config
        self.parser = parser

    def resolve(self, relative):
        if self.tracker_root is None:
            raise TrackerError(
                "no tracker root is configured for this command"
            )
        return resolve_within(self.tracker_root, relative)

    def index_note(self):
        return self.resolve(INDEX_NOTE_FILENAME)

    def require_index_note(self):
        note = self.index_note()
        if not note.is_file():
            raise NotFoundError(
                "no index note at %s: %s is not a tracker root (run '%s init')"
                % (note, self.tracker_root, PROGRAM)
            )
        return note

    def read_frontmatter(self, path):
        return self.parser.loads(Path(path).read_text(encoding="utf-8"))


# --------------------------------------------------------------------------
# Note templates.
# --------------------------------------------------------------------------


def render_index_note(prefix, created):
    return (
        "---\n"
        "prefix: %s\n"
        "created: %s\n"
        "---\n"
        "\n"
        "# %s — Issue Tracker\n"
        "\n"
        "The prefix `%s` identifies this tracker. Issue IDs are `%s-<n>` and are\n"
        "never reused. Open and archived issues are listed below in order.\n"
        "\n"
        "## Open\n"
        "\n"
        "## Archived\n"
        % (prefix, created, prefix, prefix, prefix)
    )


def render_board_base(tracker_relative):
    folder = "%s/%s" % (tracker_relative, ISSUES_DIRNAME) if tracker_relative else ISSUES_DIRNAME
    return (
        "filters:\n"
        "  and:\n"
        '    - file.inFolder("%s")\n'
        "views:\n"
        "  - type: kanban\n"
        "    name: Board\n"
        "    groupBy:\n"
        "      property: note.state\n"
        "      direction: ASC\n"
        "    groupOrder:\n"
        "      - open\n"
        "      - closed\n"
        "    order:\n"
        "      - file.name\n"
        "      - note.title\n"
        "      - note.labels\n"
        "      - note.assignee\n" % folder
    )


def render_issues_base(tracker_relative):
    folder = "%s/%s" % (tracker_relative, ISSUES_DIRNAME) if tracker_relative else ISSUES_DIRNAME
    return (
        "filters:\n"
        "  and:\n"
        '    - file.inFolder("%s")\n'
        '    - note.state == "open"\n'
        "views:\n"
        "  - type: table\n"
        "    name: Open issues\n"
        "    order:\n"
        "      - file.name\n"
        "      - note.title\n"
        "      - note.state\n"
        "      - note.labels\n"
        "      - note.assignee\n"
        "      - note.created\n"
        "      - note.updated\n"
        "    sort:\n"
        "      - property: note.created\n"
        "        direction: ASC\n" % folder
    )


# --------------------------------------------------------------------------
# Commands.
# --------------------------------------------------------------------------


def ensure_gitignore_entry(repo_root):
    path = Path(repo_root) / ".gitignore"
    entry = LOCAL_CONFIG_FILENAME
    existing = path.read_text(encoding="utf-8") if path.is_file() else ""
    if entry in existing.splitlines():
        return
    prefix = "" if not existing or existing.endswith("\n") else "\n"
    path.write_text(existing + prefix + entry + "\n", encoding="utf-8")


def cmd_init(args, context):
    prefix = args.prefix.strip()
    if not prefix or not prefix.isupper() or not prefix.replace("-", "").isalnum():
        raise TrackerError(
            "prefix %r must be uppercase letters, digits, or '-'" % args.prefix
        )

    root = context.tracker_root
    index = context.index_note()

    if index.is_file():
        existing = context.read_frontmatter(index)
        recorded = existing.get("prefix")
        if recorded != prefix:
            raise TrackerError(
                "tracker at %s already records prefix %r, not %r"
                % (root, recorded, prefix)
            )
    else:
        root.mkdir(parents=True, exist_ok=True)
        index.write_text(
            render_index_note(prefix, args.created or _today()), encoding="utf-8"
        )

    for dirname in (ISSUES_DIRNAME, ARCHIVE_DIRNAME, OUT_OF_SCOPE_DIRNAME):
        context.resolve(dirname).mkdir(parents=True, exist_ok=True)

    tracker_relative = _relative_tracker_root(context)
    for basename, renderer in (
        (BOARD_BASENAME, render_board_base),
        (ISSUES_BASENAME, render_issues_base),
    ):
        target = context.resolve(basename)
        if not target.is_file():
            target.write_text(renderer(tracker_relative), encoding="utf-8")

    config_path = context.repo_root / CONFIG_FILENAME
    config_path.write_text(
        json.dumps(
            {
                "tracker_root": context.config["tracker_root"],
                "repo_slug": args.repo_slug or context.config.get("repo_slug") or "",
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    ensure_gitignore_entry(context.repo_root)

    sys.stdout.write("%s\n" % tracker_relative)
    return EXIT_OK


def cmd_info(args, context):
    index = context.require_index_note()
    frontmatter = context.read_frontmatter(index)
    payload = {
        "tracker_root": _relative_tracker_root(context),
        "index_note": INDEX_NOTE_FILENAME,
        "prefix": frontmatter.get("prefix"),
        "frontmatter": frontmatter,
    }
    if args.json:
        sys.stdout.write(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    else:
        sys.stdout.write("tracker root: %s\n" % payload["tracker_root"])
        sys.stdout.write("index note:   %s\n" % payload["index_note"])
        sys.stdout.write("prefix:       %s\n" % payload["prefix"])
    return EXIT_OK


def _relative_tracker_root(context):
    try:
        return context.tracker_root.relative_to(context.vault).as_posix()
    except ValueError:
        return ""


def _today():
    import datetime

    return datetime.date.today().isoformat()


def cmd_commands(args, context):
    for name in sorted(COMMANDS):
        sys.stdout.write("%s\n" % name)
    return EXIT_OK


COMMANDS = {
    "commands": cmd_commands,
    "init": cmd_init,
    "info": cmd_info,
}


# --------------------------------------------------------------------------
# Entry point.
# --------------------------------------------------------------------------


def build_parser():
    parser = argparse.ArgumentParser(
        prog=PROGRAM,
        description="A confined issue tracker whose storage is a folder in an Obsidian vault.",
    )
    parser.add_argument(
        "--repo-root",
        default=".",
        help="repository holding %s (default: the current directory)" % CONFIG_FILENAME,
    )
    subparsers = parser.add_subparsers(dest="command", metavar="<command>")

    init_parser = subparsers.add_parser(
        "init", help="create the tracker root, index note, and shipped views"
    )
    init_parser.add_argument("--vault", help="absolute path to the Obsidian vault")
    init_parser.add_argument(
        "--tracker-root", required=True, help="tracker folder, relative to the vault"
    )
    init_parser.add_argument("--prefix", required=True, help="issue ID prefix, e.g. OIT")
    init_parser.add_argument("--repo-slug", help="repository slug recorded in the config")
    init_parser.add_argument("--created", help="override the index note's created date")
    init_parser.set_defaults(handler=cmd_init)

    info_parser = subparsers.add_parser(
        "info", help="report the resolved tracker root and the index note's properties"
    )
    info_parser.add_argument("--json", action="store_true", help="emit JSON")
    info_parser.set_defaults(handler=cmd_info)

    commands_parser = subparsers.add_parser(
        "commands", help="list the registered commands, one per line"
    )
    commands_parser.set_defaults(handler=cmd_commands)

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "handler", None):
        parser.print_usage(sys.stderr)
        sys.stderr.write("%s: a command is required\n" % PROGRAM)
        return EXIT_REFUSED

    repo_root = Path(args.repo_root).expanduser().resolve()
    try:
        parser_impl = select_parser()
        if args.command == "commands":
            context = Context(repo_root, None, None, {}, parser_impl)
        elif args.command == "init":
            config = {"tracker_root": args.tracker_root}
            vault = resolve_vault(repo_root, args.vault)
            if not vault.is_dir():
                raise NotFoundError("vault %s is not a directory" % vault)
            tracker_root = resolve_within(vault, args.tracker_root)
            if tracker_root == vault:
                raise TrackerError(
                    "refusing a tracker root that resolves to the vault root (%s); "
                    "the tracker must be confined to a folder inside the vault" % vault
                )
            context = Context(repo_root, vault, tracker_root, config, parser_impl)
        else:
            vault, tracker_root, config = resolve_tracker_root(repo_root)
            context = Context(repo_root, vault, tracker_root, config, parser_impl)
        return args.handler(args, context)
    except TrackerError as error:
        sys.stderr.write("%s: %s\n" % (PROGRAM, error))
        return error.exit_code
    except OSError as error:
        sys.stderr.write("%s: %s\n" % (PROGRAM, error))
        return EXIT_REFUSED


if __name__ == "__main__":
    sys.exit(main())
