#!/usr/bin/env python3
"""obsidian-issues: a confined issue tracker whose storage is a folder in an Obsidian vault.

Every path the CLI touches is resolved through `resolve_within`, which refuses
anything that leaves the tracker root. Commands are registered in `COMMANDS` and
receive a `Context` whose only path constructor is that chokepoint, so a new
command inherits confinement instead of reimplementing it.

Standard library only. PyYAML is never imported at module import time; the
frontmatter parser is selected through `select_parser`, which prefers a
PyYAML-backed implementation when `yaml` is importable and falls back to the
built-in subset parser otherwise. `OBSIDIAN_ISSUES_PARSER=pyyaml|subset` forces
one path so both stay tested.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import sys
from pathlib import Path, PureWindowsPath

PROGRAM = "obsidian-issues"

CONFIG_FILENAME = ".obsidian-issues.json"
LOCAL_CONFIG_FILENAME = ".obsidian-issues.local.json"
VAULT_ENV = "OBSIDIAN_ISSUES_VAULT"
PARSER_ENV = "OBSIDIAN_ISSUES_PARSER"
AUTHOR_ENV = "OBSIDIAN_ISSUES_AUTHOR"

INDEX_NOTE_FILENAME = "index.md"
ISSUES_DIRNAME = "issues"
ARCHIVE_DIRNAME = "archive"
OUT_OF_SCOPE_DIRNAME = "out-of-scope"
BOARD_BASENAME = "board.base"
ISSUES_BASENAME = "issues.base"

COMMENTS_HEADING = "## Comments"
ISSUE_ID_PATTERN = re.compile(r"^(?P<prefix>[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*)-(?P<number>\d+)$")
COMMENT_SEPARATOR = "\u2014"

DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIMESTAMP_PATTERN = re.compile(
    r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})?$"
)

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
    if DATE_PATTERN.match(token) or TIMESTAMP_PATTERN.match(token):
        return token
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
            if line[:1] in (" ", "\t"):
                raise FrontmatterError(
                    "indented frontmatter line is not a list item: %r" % line
                )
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
                formatted = _format_scalar(value)
                lines.append("%s:%s" % (key, " " + formatted if formatted else ""))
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


def _import_yaml():
    """Return the `yaml` module, or None. Imported here so module import stays stdlib-only."""
    try:
        import yaml
    except ImportError:
        return None
    return yaml


def _normalize_value(value):
    """Dates and datetimes become ISO strings, so both parsers agree and JSON can carry them."""
    if isinstance(value, (datetime.datetime, datetime.date)):
        return value.isoformat()
    if isinstance(value, (list, tuple)):
        return [_normalize_value(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _normalize_value(item) for key, item in value.items()}
    return value


class PyYamlFrontmatter:
    """Real YAML through PyYAML, imported lazily so a bare machine still runs."""

    name = "pyyaml"

    def __init__(self):
        self._yaml = _import_yaml()
        if self._yaml is None:
            raise TrackerError(
                "%s=pyyaml was requested but PyYAML is not importable; "
                "install PyYAML or set %s=subset" % (PARSER_ENV, PARSER_ENV)
            )

    def loads(self, text):
        block, _body = split_frontmatter(text)
        if block is None:
            return {}
        try:
            data = self._yaml.safe_load(block)
        except self._yaml.YAMLError as error:
            raise FrontmatterError(
                "cannot parse frontmatter with PyYAML: %s" % error
            )
        if data is None:
            return {}
        if not isinstance(data, dict):
            raise FrontmatterError(
                "frontmatter must be a mapping, not %s" % type(data).__name__
            )
        return {str(key): _normalize_value(value) for key, value in data.items()}

    def dumps(self, mapping):
        return self._yaml.safe_dump(
            dict(mapping),
            sort_keys=False,
            allow_unicode=True,
            default_flow_style=False,
        )


PARSERS = {SubsetFrontmatter.name: SubsetFrontmatter, PyYamlFrontmatter.name: PyYamlFrontmatter}


def select_parser():
    """Pick the frontmatter parser: forced by env, else PyYAML when importable, else subset."""
    requested = os.environ.get(PARSER_ENV, "").strip()
    if requested:
        if requested not in PARSERS:
            raise TrackerError(
                "unknown %s value %r; known parsers: %s"
                % (PARSER_ENV, requested, ", ".join(sorted(PARSERS)))
            )
        return PARSERS[requested]()
    if _import_yaml() is not None:
        return PyYamlFrontmatter()
    return SubsetFrontmatter()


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


def validate_windows_path_components(parts, label):
    """Refuse names that cannot be represented as ordinary Windows folders."""
    reserved = {"CON", "PRN", "AUX", "NUL"}
    reserved.update("COM%d" % number for number in range(1, 10))
    reserved.update("LPT%d" % number for number in range(1, 10))
    for part in parts:
        if part in ("", "."):
            continue
        if (
            any(character in part for character in '<>:"|?*')
            or part.endswith((" ", "."))
            or part.split(".", 1)[0].upper() in reserved
        ):
            raise TrackerError(
                "%s contains a non-portable path component %r" % (label, part)
            )


def validate_relative_directory(value, label):
    """Validate a portable relative directory that remains beneath the vault."""
    if not isinstance(value, str) or not value.strip() or "\x00" in value:
        raise TrackerError("%s must be a non-empty relative path" % label)
    path = Path(value)
    windows_path = PureWindowsPath(value)
    if (
        path.is_absolute()
        or windows_path.is_absolute()
        or windows_path.drive
        or "\\" in value
    ):
        raise TrackerError("%s must be a relative path, not an absolute path" % label)
    if any(part == ".." for part in path.parts) or ".." in windows_path.parts:
        raise TrackerError("%s must not contain '..' traversal" % label)
    validate_windows_path_components(path.parts, label)
    return value


def validate_repo_slug(value):
    """Validate one portable path component for a project's isolated tracker."""
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise TrackerError("repo_slug must be a non-empty path component")
    if (
        value in (".", "..")
        or "/" in value
        or "\\" in value
        or "\x00" in value
        or Path(value).is_absolute()
        or PureWindowsPath(value).is_absolute()
        or PureWindowsPath(value).drive
    ):
        raise TrackerError("repo_slug must be one relative path component")
    validate_windows_path_components((value,), "repo_slug")
    return value


def load_committed_config(repo_root):
    path = Path(repo_root) / CONFIG_FILENAME
    config = read_json_file(path, "tracker config")
    if not isinstance(config, dict):
        raise TrackerError("tracker config at %s must be a JSON object" % path)
    if "tracker_root" in config and "trackers_dir" not in config:
        raise TrackerError(
            "tracker config at %s uses the legacy 'tracker_root' setting; "
            "run init with --trackers-dir and --repo-slug to select its project root"
            % path
        )
    try:
        validate_relative_directory(config.get("trackers_dir"), "trackers_dir")
        validate_repo_slug(config.get("repo_slug"))
    except TrackerError as error:
        raise TrackerError("invalid tracker config at %s: %s" % (path, error))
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


def resolve_tracker_root(
    repo_root, explicit_vault=None, trackers_dir=None, repo_slug=None
):
    """Resolve <vault>/<trackers_dir>/<repo_slug> once, with both boundaries checked."""
    if trackers_dir is None:
        config = load_committed_config(repo_root)
        trackers_dir = config["trackers_dir"]
        repo_slug = config["repo_slug"]
    else:
        config = {"trackers_dir": trackers_dir, "repo_slug": repo_slug}

    validate_relative_directory(trackers_dir, "trackers_dir")
    validate_repo_slug(repo_slug)
    vault = resolve_vault(repo_root, explicit_vault)
    if not vault.is_dir():
        raise NotFoundError("vault %s is not a directory" % vault)
    trackers_parent = resolve_within(vault, trackers_dir)
    project_path = trackers_parent / repo_slug
    if project_path.is_symlink():
        raise TrackerError(
            "refusing repo_slug %r because its tracker root is a symlink" % repo_slug
        )
    tracker_root = resolve_within(trackers_parent, repo_slug)
    if tracker_root == trackers_parent:
        raise TrackerError("refusing an empty repo_slug for the tracker root")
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


def _base_preamble(tracker_relative, extra_filters=()):
    """The `filters:` block both shipped views share, scoped to `issues/`."""
    folder = (
        "%s/%s" % (tracker_relative, ISSUES_DIRNAME)
        if tracker_relative
        else ISSUES_DIRNAME
    )
    lines = ["filters:\n", "  and:\n", '    - file.inFolder("%s")\n' % folder]
    for extra in extra_filters:
        lines.append("    - %s\n" % extra)
    return "".join(lines)


def render_board_base(tracker_relative):
    return _base_preamble(tracker_relative) + (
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
        "      - note.assignee\n"
    )


def render_issues_base(tracker_relative):
    return _base_preamble(tracker_relative, ('note.state == "open"',)) + (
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
        "        direction: ASC\n"
    )


# --------------------------------------------------------------------------
# Issue notes: reading, writing, and the index note's ordered lists.
# --------------------------------------------------------------------------


def _as_text(value):
    if value is None:
        return None
    if isinstance(value, str):
        return value.strip() or None
    return str(value)


def _as_list(value):
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [str(item) for item in value if item is not None and str(item).strip()]
    text = str(value).strip()
    return [text] if text else []


def _dedupe(values):
    seen = []
    for value in values:
        text = str(value).strip()
        if text and text not in seen:
            seen.append(text)
    return seen


#: The markers that make a value a wikilink rather than a bare issue ID.
WIKILINK_MARKERS = ("[[", "]]")


def _refuse_wikilink(property_name, value, where=None):
    """Refuse a wikilink where frontmatter expects a bare issue ID.

    `parent` and `blocked_by` are compared as bare IDs by every graph query, so a
    link written here silently drops the issue out of `list --parent` and
    `frontier`. Bodies are prose and keep their wikilinks; only frontmatter is
    checked.
    """
    text = "" if value is None else str(value)
    if not any(marker in text for marker in WIKILINK_MARKERS):
        return
    location = "%s: " % where if where else ""
    raise TrackerError(
        "%s%s takes a bare issue ID, not a wikilink: %s"
        % (location, property_name, text)
    )


def _refuse_wikilinks(property_name, values, where=None):
    """The list form: `blocked_by` holds many IDs, so every element is checked."""
    for value in values or ():
        _refuse_wikilink(property_name, value, where)


def _issue_relative(dirname, issue_id):
    return "%s/%s.md" % (dirname, issue_id)


#: The frontmatter schema: one key per property, with the coercion each key needs
#: on read. `_frontmatter_mapping` writes exactly these keys, in this order, and
#: `load_issue` and `cmd_create` both build their record from the same list.
FRONTMATTER_FIELDS = (
    ("id", _as_text),
    ("title", lambda value: _as_text(value) or ""),
    ("state", lambda value: _as_text(value) or "open"),
    ("labels", _as_list),
    ("created", _as_text),
    ("updated", _as_text),
    ("closed", _as_text),
    ("parent", _as_text),
    ("blocked_by", _as_list),
    ("assignee", _as_text),
)

FRONTMATTER_KEYS = tuple(key for key, _coerce in FRONTMATTER_FIELDS)


def _scan_issue_paths(context, dirname):
    """Every `.md` note in one issue folder, each resolved through the chokepoint."""
    folder = context.resolve(dirname)
    if not folder.is_dir():
        return []
    paths = []
    for entry in sorted(folder.iterdir(), key=lambda item: item.name):
        if entry.suffix != ".md" or not entry.is_file():
            continue
        relative = "%s/%s" % (dirname, entry.name)
        paths.append((relative, context.resolve(relative)))
    return paths


def split_comments(body):
    """Split a note body into (body without comments, parsed comments)."""
    lines = body.splitlines(keepends=True)
    start = None
    for index, line in enumerate(lines):
        if line.strip() == COMMENTS_HEADING:
            start = index
            break
    if start is None:
        return body.rstrip("\n"), []
    return "".join(lines[:start]).rstrip("\n"), _parse_comments(lines[start + 1 :])


def split_comments_tail(body):
    """Split a note body into (body without comments, the verbatim comments tail).

    The tail is returned byte for byte so a rewrite of the frontmatter or the body
    cannot disturb a comment that was appended earlier.
    """
    lines = body.splitlines(keepends=True)
    for index, line in enumerate(lines):
        if line.strip() == COMMENTS_HEADING:
            return "".join(lines[:index]).strip("\n"), "".join(lines[index:])
    return body.strip("\n"), None


def has_comments_heading(text):
    return any(line.strip() == COMMENTS_HEADING for line in text.splitlines())


def _parse_comments(lines):
    comments = []
    current = None
    for line in lines:
        stripped = line.rstrip("\n")
        if stripped.startswith("### "):
            if current is not None:
                current["body"] = current["body"].strip("\n")
                comments.append(current)
            date, author = _parse_comment_heading(stripped[4:])
            current = {"date": date, "author": author, "body": ""}
            continue
        if current is None:
            continue
        current["body"] += stripped + "\n"
    if current is not None:
        current["body"] = current["body"].strip("\n")
        comments.append(current)
    return comments


def _parse_comment_heading(text):
    text = text.strip()
    for separator in (COMMENT_SEPARATOR, " - "):
        if separator in text:
            date, _, author = text.partition(separator)
            return date.strip(), author.strip()
    return text, ""


def load_issue(context, relative, path):
    """Read one note into an issue record, or None when it carries no `id`."""
    text = Path(path).read_text(encoding="utf-8")
    frontmatter = context.parser.loads(text)
    record = {
        key: coerce(frontmatter.get(key)) for key, coerce in FRONTMATTER_FIELDS
    }
    if record["id"] is None:
        return None
    # A hand-edited note is caught here, so every command that walks the graph
    # fails loudly instead of quietly leaving the issue out of its results.
    _refuse_wikilink("parent", record["parent"], relative)
    _refuse_wikilinks("blocked_by", record["blocked_by"], relative)
    _block, raw_body = split_frontmatter(text)
    body, comments = split_comments(raw_body)
    record["path"] = relative
    record["body"] = body.strip("\n")
    record["comments"] = comments
    return record


def _issue_projection(issue):
    """One issue as JSON: every property, without the body or the parsed comments."""
    return {
        key: value for key, value in issue.items() if key not in ("body", "comments")
    }


def _issue_sort_key(issue):
    match = ISSUE_ID_PATTERN.match(issue["id"])
    if match:
        return (match.group("prefix"), int(match.group("number")))
    return (issue["id"], 0)


def collect_issues(context):
    """Every issue note in `issues/` and `archive/`, ordered by ID."""
    issues = []
    for dirname in (ISSUES_DIRNAME, ARCHIVE_DIRNAME):
        for relative, path in _scan_issue_paths(context, dirname):
            issue = load_issue(context, relative, path)
            if issue is None:
                continue
            issue["location"] = dirname
            issues.append(issue)
    issues.sort(key=_issue_sort_key)
    return issues


def find_issue(context, raw_id):
    wanted = (raw_id or "").strip().upper()
    if not wanted:
        raise TrackerError("an issue ID is required")
    for issue in collect_issues(context):
        if issue["id"].upper() == wanted:
            return issue
    raise NotFoundError(
        "no issue %s in tracker %s" % (raw_id, context.tracker_root)
    )


def next_issue_number(context, prefix):
    """Maximum existing number for `prefix` across issues/ and archive/, plus one.

    The number is read from each note's `id` property, not from its filename, so a
    note named `notes.md` that records `id: OIT-7` still holds number 7. The
    filename is kept as a second candidate so a note whose frontmatter is missing
    its `id` cannot have its number recycled either.
    """
    pattern = re.compile(r"^%s-(\d+)$" % re.escape(prefix))
    highest = 0
    for dirname in (ISSUES_DIRNAME, ARCHIVE_DIRNAME):
        for relative, path in _scan_issue_paths(context, dirname):
            candidates = [Path(relative).stem]
            recorded = _as_text(context.read_frontmatter(path).get("id"))
            if recorded:
                candidates.append(recorded)
            for candidate in candidates:
                match = pattern.match(candidate)
                if match:
                    highest = max(highest, int(match.group(1)))
    return highest + 1


def _frontmatter_mapping(issue):
    """The frontmatter schema, in one place, in a stable key order."""
    return {key: issue[key] for key in FRONTMATTER_KEYS}


WIKILINK_PATTERN = re.compile(r"(\[\[[^\]]*\]\])")
BARE_ISSUE_ID_PATTERN = re.compile(
    r"(?<![\w-])([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*-\d+)(?![\w-])"
)


def _link_issue_references(body, known_ids):
    """Rewrite bare issue IDs in body prose as Obsidian wikilinks.

    Only IDs the tracker actually holds are linked, so text that merely looks like
    an ID (a standard such as UTF-8) is left alone. Existing wikilinks are split
    out and rejoined verbatim, which keeps the rewrite idempotent.
    """
    if not body or not known_ids:
        return body
    known = {value.upper() for value in known_ids}
    pieces = WIKILINK_PATTERN.split(body)
    for index, piece in enumerate(pieces):
        if index % 2:
            continue
        pieces[index] = BARE_ISSUE_ID_PATTERN.sub(
            lambda match: (
                "[[%s]]" % match.group(1)
                if match.group(1).upper() in known
                else match.group(0)
            ),
            piece,
        )
    return "".join(pieces)


def render_issue_note(parser, issue, comments_tail=None, known_ids=None):
    frontmatter = _frontmatter_mapping(issue)
    body = issue["body"].strip("\n")
    if known_ids is not None:
        body = _link_issue_references(body, known_ids)
    parts = ["---\n", parser.dumps(frontmatter), "---\n"]
    if body:
        parts.append("\n%s\n" % body)
    if comments_tail:
        parts.append("\n%s" % comments_tail)
    else:
        parts.append("\n%s\n" % COMMENTS_HEADING)
        for comment in issue.get("comments") or []:
            heading = comment["date"]
            if comment["author"]:
                heading = "%s %s %s" % (heading, COMMENT_SEPARATOR, comment["author"])
            text = comment["body"]
            if known_ids is not None:
                text = _link_issue_references(text, known_ids)
            parts.append("\n### %s\n\n%s\n" % (heading, text))
    return "".join(parts)


def write_issue_frontmatter(context, issue):
    """Rewrite one note's frontmatter, leaving its body and comments byte-identical.

    Only the block between the two `---` fences is regenerated, so a state or
    label change cannot reformat, reorder, or drop anything below it.
    """
    path = context.resolve(issue["path"])
    text = path.read_text(encoding="utf-8")
    block, body = split_frontmatter(text)
    if block is None:
        raise FrontmatterError(
            "issue note %s has no frontmatter block to rewrite" % issue["path"]
        )
    path.write_text(
        "---\n%s---\n%s" % (context.parser.dumps(_frontmatter_mapping(issue)), body),
        encoding="utf-8",
    )


def _replace_section(text, heading, body):
    """Replace one `## <heading>` section's ordered list, leaving every other line alone."""
    pattern = re.compile(r"^## %s[ \t]*\n" % re.escape(heading), re.MULTILINE)
    match = pattern.search(text)
    if match is None:
        suffix = "" if text.endswith("\n") or not text else "\n"
        return "%s%s\n## %s\n\n%s" % (text, suffix, heading, body + "\n" if body else "")
    start = match.end()
    following = re.compile(r"^## ", re.MULTILINE).search(text, start)
    end = following.start() if following else len(text)
    lines = text[start:end].splitlines(keepends=True)

    first = last = None
    for index, line in enumerate(lines):
        if re.match(r"^\d+\. ", line):
            if first is None:
                first = index
            last = index
        elif first is not None:
            break

    if first is None:
        insert_at = 0
        while insert_at < len(lines) and not lines[insert_at].strip():
            insert_at += 1
        inserted = [body + "\n", "\n"] if body else []
        return text[:start] + "".join(lines[:insert_at] + inserted + lines[insert_at:]) + text[end:]

    replacement = [body + "\n"] if body else []
    return text[:start] + "".join(lines[:first] + replacement + lines[last + 1 :]) + text[end:]


def _render_index_items(issues):
    return "\n".join(
        "%d. [[%s]] %s %s" % (position, issue["id"], COMMENT_SEPARATOR, issue["title"])
        for position, issue in enumerate(issues, 1)
    )


def refresh_index(context, issues):
    """Keep the index note's ordered Open and Archived lists current."""
    index = context.require_index_note()
    text = index.read_text(encoding="utf-8")
    open_issues = [
        issue
        for issue in issues
        if issue["location"] == ISSUES_DIRNAME and issue["state"] != "closed"
    ]
    archived_issues = [
        issue for issue in issues if issue["location"] == ARCHIVE_DIRNAME
    ]
    text = _replace_section(text, "Open", _render_index_items(open_issues))
    text = _replace_section(text, "Archived", _render_index_items(archived_issues))
    index.write_text(text, encoding="utf-8")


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
                "trackers_dir": context.config["trackers_dir"],
                "repo_slug": context.config["repo_slug"],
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
        "parser": context.parser.name,
        "frontmatter": frontmatter,
    }
    if args.json:
        sys.stdout.write(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    else:
        sys.stdout.write("tracker root: %s\n" % payload["tracker_root"])
        sys.stdout.write("index note:   %s\n" % payload["index_note"])
        sys.stdout.write("prefix:       %s\n" % payload["prefix"])
        sys.stdout.write("parser:       %s\n" % payload["parser"])
    return EXIT_OK


def cmd_create(args, context):
    title = (args.title or "").strip()
    if not title:
        raise TrackerError("an issue needs a non-empty --title")
    _refuse_wikilink("parent", args.parent)
    _refuse_wikilinks("blocked_by", args.blocked_by)

    index = context.require_index_note()
    prefix = _as_text(context.read_frontmatter(index).get("prefix"))
    if prefix is None:
        raise TrackerError("the index note at %s records no prefix" % index)

    issue_id = "%s-%d" % (prefix, next_issue_number(context, prefix))
    today = _today()
    properties = {
        "id": issue_id,
        "title": title,
        "state": "open",
        "labels": _dedupe(args.label or []),
        "created": today,
        "updated": today,
        "closed": None,
        "parent": _as_text(args.parent),
        "blocked_by": _dedupe(args.blocked_by or []),
        "assignee": _as_text(args.assignee),
    }
    issue = {key: properties[key] for key in FRONTMATTER_KEYS}
    issue["body"] = args.body or ""

    relative = _issue_relative(ISSUES_DIRNAME, issue_id)
    target = context.resolve(relative)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        render_issue_note(
            context.parser,
            issue,
            known_ids=[item["id"] for item in collect_issues(context)],
        ),
        encoding="utf-8",
    )

    refresh_index(context, collect_issues(context))
    sys.stdout.write("%s\n" % issue_id)
    return EXIT_OK


def cmd_view(args, context):
    issue = find_issue(context, args.issue_id)
    if args.json:
        sys.stdout.write(json.dumps(issue, indent=2, sort_keys=True) + "\n")
        return EXIT_OK

    rows = [
        ("id", issue["id"]),
        ("title", issue["title"]),
        ("state", issue["state"]),
        ("labels", ", ".join(issue["labels"]) or "-"),
        ("created", issue["created"] or "-"),
        ("updated", issue["updated"] or "-"),
        ("closed", issue["closed"] or "-"),
        ("parent", issue["parent"] or "-"),
        ("blocked_by", ", ".join(issue["blocked_by"]) or "-"),
        ("assignee", issue["assignee"] or "-"),
        ("path", issue["path"]),
    ]
    width = max(len(name) for name, _value in rows) + 1
    for name, value in rows:
        sys.stdout.write("%s %s\n" % ((name + ":").ljust(width), value))
    if issue["body"]:
        sys.stdout.write("\n%s\n" % issue["body"])
    if issue["comments"]:
        sys.stdout.write("\n%s\n" % COMMENTS_HEADING)
        for comment in issue["comments"]:
            sys.stdout.write(
                "\n### %s %s %s\n%s\n"
                % (comment["date"], COMMENT_SEPARATOR, comment["author"], comment["body"])
            )
    return EXIT_OK


def cmd_edit(args, context):
    issue = find_issue(context, args.issue_id)

    given = (args.title, args.body, args.label, args.assignee, args.parent, args.blocked_by)
    if all(value is None for value in given):
        raise TrackerError(
            "edit needs at least one of --title, --body, --label, --assignee, "
            "--parent, or --blocked-by"
        )
    _refuse_wikilink("parent", args.parent)
    _refuse_wikilinks("blocked_by", args.blocked_by)

    if args.title is not None:
        title = args.title.strip()
        if not title:
            raise TrackerError("an issue needs a non-empty --title")
        issue["title"] = title
    if args.body is not None:
        issue["body"] = args.body
    if args.label is not None:
        issue["labels"] = _dedupe(args.label)
    if args.assignee is not None:
        issue["assignee"] = _as_text(args.assignee)
    if args.parent is not None:
        issue["parent"] = _as_text(args.parent)
    if args.blocked_by is not None:
        issue["blocked_by"] = _dedupe(args.blocked_by)

    issue["updated"] = _today()

    path = context.resolve(issue["path"])
    text = path.read_text(encoding="utf-8")
    _frontmatter, raw_body = split_frontmatter(text)
    _body, comments_tail = split_comments_tail(raw_body)
    path.write_text(
        render_issue_note(
            context.parser,
            issue,
            comments_tail,
            known_ids=[item["id"] for item in collect_issues(context)],
        ),
        encoding="utf-8",
    )

    refresh_index(context, collect_issues(context))
    sys.stdout.write("%s\n" % issue["id"])
    return EXIT_OK


def _resolve_author(explicit):
    if explicit is not None:
        author = explicit.strip()
        if not author:
            raise TrackerError("--author must not be empty")
        return author
    for key in (AUTHOR_ENV, "USER", "LOGNAME"):
        value = os.environ.get(key, "").strip()
        if value:
            return value
    return "unknown"


def cmd_comment(args, context):
    issue = find_issue(context, args.issue_id)

    body = (args.body or "").strip("\n")
    if not body.strip():
        raise TrackerError("a comment needs a non-empty --body")

    body = _link_issue_references(
        body, [item["id"] for item in collect_issues(context)]
    )

    date = (args.date or "").strip() or _today()
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", date):
        raise TrackerError("--date must be YYYY-MM-DD, not %r" % args.date)

    author = _resolve_author(args.author)

    path = context.resolve(issue["path"])
    text = path.read_text(encoding="utf-8")
    block = "\n### %s %s %s\n\n%s\n" % (date, COMMENT_SEPARATOR, author, body)
    if not has_comments_heading(text):
        block = "\n%s\n%s" % (COMMENTS_HEADING, block)
    path.write_text(text + block, encoding="utf-8")

    sys.stdout.write("%s\n" % issue["id"])
    return EXIT_OK


def _requested_state(args):
    requested = (args.state or "").strip().lower()
    if args.all:
        if requested and requested != "all":
            raise TrackerError(
                "--all conflicts with --state %s; pass one or the other" % args.state
            )
        return "all"
    if not requested:
        return "open"
    if requested not in ("open", "closed", "all"):
        raise TrackerError("--state must be open, closed, or all")
    return requested


def cmd_list(args, context):
    context.require_index_note()
    state = _requested_state(args)
    label = (args.label or "").strip()
    parent = (args.parent or "").strip().upper()
    assignee = (args.assignee or "").strip()

    selected = []
    for issue in collect_issues(context):
        if state != "all" and issue["state"] != state:
            continue
        if label and label not in issue["labels"]:
            continue
        if parent and (issue["parent"] or "").upper() != parent:
            continue
        if assignee and (issue["assignee"] or "") != assignee:
            continue
        selected.append(issue)

    if args.json:
        payload = [_issue_projection(issue) for issue in selected]
        sys.stdout.write(json.dumps(payload, indent=2, sort_keys=True) + "\n")
        return EXIT_OK

    for issue in selected:
        sys.stdout.write(
            "%s  %s  %s  %s\n"
            % (
                issue["id"],
                issue["state"],
                ", ".join(issue["labels"]) or "-",
                issue["title"],
            )
        )
    return EXIT_OK


def cmd_close(args, context):
    issue = find_issue(context, args.issue_id)
    if issue["state"] == "closed" and issue["closed"]:
        sys.stdout.write("%s\n" % issue["id"])
        return EXIT_OK

    today = _today()
    issue["state"] = "closed"
    issue["closed"] = today
    issue["updated"] = today
    write_issue_frontmatter(context, issue)
    refresh_index(context, collect_issues(context))
    sys.stdout.write("%s\n" % issue["id"])
    return EXIT_OK


def cmd_reopen(args, context):
    issue = find_issue(context, args.issue_id)
    if issue["location"] == ARCHIVE_DIRNAME:
        raise TrackerError(
            "refusing to reopen %s: it is archived, and reopening it in place would "
            "leave the index note and 'list' disagreeing; run '%s unarchive %s' first"
            % (issue["id"], PROGRAM, issue["id"])
        )
    if issue["state"] == "open" and issue["closed"] is None:
        sys.stdout.write("%s\n" % issue["id"])
        return EXIT_OK

    issue["state"] = "open"
    issue["closed"] = None
    issue["updated"] = _today()
    write_issue_frontmatter(context, issue)
    refresh_index(context, collect_issues(context))
    sys.stdout.write("%s\n" % issue["id"])
    return EXIT_OK


def _move_issue_note(context, issue, destination_dirname):
    """Move one issue note into `destination_dirname`, through the chokepoint.

    Both ends are resolved by `resolve_within`, so a note or folder that is a
    symlink out of the tracker root is refused before anything moves.
    """
    source = context.resolve(issue["path"])
    relative = _issue_relative(destination_dirname, issue["id"])
    destination = context.resolve(relative)
    if destination.exists():
        raise TrackerError(
            "refusing to overwrite %s: a note for %s is already there"
            % (relative, issue["id"])
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    source.rename(destination)
    return relative


def cmd_archive(args, context):
    if args.closed:
        if args.issue_id:
            raise TrackerError("archive takes an issue ID or --closed, not both")
        context.require_index_note()
        targets = [
            issue
            for issue in collect_issues(context)
            if issue["location"] == ISSUES_DIRNAME and issue["state"] == "closed"
        ]
        moved = [
            _move_issue_note(context, issue, ARCHIVE_DIRNAME) for issue in targets
        ]
        if moved:
            refresh_index(context, collect_issues(context))
        for relative in moved:
            sys.stdout.write("%s\n" % relative)
        return EXIT_OK

    if not args.issue_id:
        raise TrackerError("archive needs an issue ID or --closed")

    issue = find_issue(context, args.issue_id)
    if issue["location"] == ARCHIVE_DIRNAME:
        sys.stdout.write("%s\n" % issue["path"])
        return EXIT_OK
    if issue["state"] != "closed":
        raise TrackerError(
            "refusing to archive %s: it is open, and closing and archiving are "
            "distinct; close it first" % issue["id"]
        )

    relative = _move_issue_note(context, issue, ARCHIVE_DIRNAME)
    refresh_index(context, collect_issues(context))
    sys.stdout.write("%s\n" % relative)
    return EXIT_OK


def cmd_unarchive(args, context):
    issue = find_issue(context, args.issue_id)
    if issue["location"] == ISSUES_DIRNAME:
        sys.stdout.write("%s\n" % issue["path"])
        return EXIT_OK

    relative = _move_issue_note(context, issue, ISSUES_DIRNAME)
    refresh_index(context, collect_issues(context))
    sys.stdout.write("%s\n" % relative)
    return EXIT_OK


def _requested_labels(args):
    labels = []
    for raw in args.labels:
        text = (raw or "").strip()
        if not text:
            raise TrackerError("a label must be a non-empty string")
        labels.append(text)
    return labels


def cmd_label_add(args, context):
    requested = _requested_labels(args)
    issue = find_issue(context, args.issue_id)

    labels = list(issue["labels"])
    added = [label for label in _dedupe(requested) if label not in labels]
    if added:
        issue["labels"] = labels + added
        issue["updated"] = _today()
        write_issue_frontmatter(context, issue)
        refresh_index(context, collect_issues(context))
    sys.stdout.write("%s\n" % issue["id"])
    return EXIT_OK


def cmd_label_remove(args, context):
    requested = _requested_labels(args)
    issue = find_issue(context, args.issue_id)

    removed = [label for label in issue["labels"] if label in requested]
    if removed:
        issue["labels"] = [
            label for label in issue["labels"] if label not in requested
        ]
        issue["updated"] = _today()
        write_issue_frontmatter(context, issue)
        refresh_index(context, collect_issues(context))
    sys.stdout.write("%s\n" % issue["id"])
    return EXIT_OK


def cmd_block(args, context):
    blocker = find_issue(context, args.blocker)
    blocked = find_issue(context, args.blocked)
    if blocker["id"].upper() == blocked["id"].upper():
        raise TrackerError(
            "refusing to record %s as blocking itself" % blocked["id"]
        )
    if blocker["id"].upper() not in [value.upper() for value in blocked["blocked_by"]]:
        blocked["blocked_by"] = blocked["blocked_by"] + [blocker["id"]]
        blocked["updated"] = _today()
        write_issue_frontmatter(context, blocked)
    sys.stdout.write("%s\n" % blocked["id"])
    return EXIT_OK


def cmd_unblock(args, context):
    blocker = find_issue(context, args.blocker)
    blocked = find_issue(context, args.blocked)
    remaining = [
        value
        for value in blocked["blocked_by"]
        if value.upper() != blocker["id"].upper()
    ]
    if len(remaining) == len(blocked["blocked_by"]):
        return EXIT_OK
    blocked["blocked_by"] = remaining
    blocked["updated"] = _today()
    write_issue_frontmatter(context, blocked)
    sys.stdout.write("%s\n" % blocked["id"])
    return EXIT_OK


def _blockers_satisfied(issue, by_id):
    """True when every blocker exists and is closed. A dangling blocker holds work back."""
    for blocker_id in issue["blocked_by"]:
        blocker = by_id.get(blocker_id.upper())
        if blocker is None or blocker["state"] != "closed":
            return False
    return True


def cmd_frontier(args, context):
    parent = find_issue(context, args.parent)
    issues = collect_issues(context)
    by_id = {issue["id"].upper(): issue for issue in issues}
    children = [
        issue
        for issue in issues
        if (issue["parent"] or "").upper() == parent["id"].upper()
    ]

    selected = [
        issue
        for issue in children
        if issue["state"] == "open"
        and not issue["assignee"]
        and _blockers_satisfied(issue, by_id)
        and (args.label is None or args.label in issue["labels"])
    ]

    if args.json:
        payload = [_issue_projection(issue) for issue in selected]
        sys.stdout.write(json.dumps(payload, indent=2, sort_keys=True) + "\n")
        return EXIT_OK

    for issue in selected:
        sys.stdout.write("%s  %s\n" % (issue["id"], issue["title"]))
    return EXIT_OK


def _relative_tracker_root(context):
    try:
        return context.tracker_root.relative_to(context.vault).as_posix()
    except ValueError:
        return ""


def _today():
    return datetime.date.today().isoformat()


def cmd_commands(args, context):
    for name in sorted(COMMANDS):
        sys.stdout.write("%s\n" % name)
    return EXIT_OK


COMMANDS = {
    "archive": cmd_archive,
    "block": cmd_block,
    "close": cmd_close,
    "commands": cmd_commands,
    "comment": cmd_comment,
    "create": cmd_create,
    "edit": cmd_edit,
    "frontier": cmd_frontier,
    "init": cmd_init,
    "info": cmd_info,
    "label add": cmd_label_add,
    "label remove": cmd_label_remove,
    "list": cmd_list,
    "reopen": cmd_reopen,
    "unarchive": cmd_unarchive,
    "unblock": cmd_unblock,
    "view": cmd_view,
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
        "--trackers-dir",
        required=True,
        help="parent directory for project trackers, relative to the vault",
    )
    init_parser.add_argument("--prefix", required=True, help="issue ID prefix, e.g. OIT")
    init_parser.add_argument(
        "--repo-slug",
        help="single project tracker folder name (default: repository directory name)",
    )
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

    create_parser = subparsers.add_parser(
        "create", help="create an issue and print its ID on stdout"
    )
    create_parser.add_argument("--title", required=True, help="issue title")
    create_parser.add_argument("--body", default="", help="issue body, as markdown")
    create_parser.add_argument(
        "--label",
        action="append",
        default=[],
        help="label to attach; repeat for several",
    )
    create_parser.add_argument("--parent", help="parent issue ID, e.g. a map")
    create_parser.add_argument(
        "--blocked-by",
        action="append",
        default=[],
        dest="blocked_by",
        help="issue ID that must close first; repeat for several",
    )
    create_parser.add_argument("--assignee", help="who holds the issue")
    create_parser.set_defaults(handler=cmd_create)

    view_parser = subparsers.add_parser(
        "view", help="print one issue's properties, body, and comments"
    )
    view_parser.add_argument("issue_id", metavar="ID", help="issue ID, e.g. OIT-1")
    view_parser.add_argument("--json", action="store_true", help="emit JSON")
    view_parser.set_defaults(handler=cmd_view)

    edit_parser = subparsers.add_parser(
        "edit",
        help="change an issue's title, body, labels, assignee, parent, or blockers",
    )
    edit_parser.add_argument("issue_id", metavar="ID", help="issue ID, e.g. OIT-1")
    edit_parser.add_argument("--title", help="replacement title")
    edit_parser.add_argument("--body", help="replacement body, as markdown")
    edit_parser.add_argument(
        "--label",
        action="append",
        default=None,
        help="replacement label; repeat for several (replaces the whole list)",
    )
    edit_parser.add_argument(
        "--assignee", help="replacement assignee; an empty value clears it"
    )
    edit_parser.add_argument("--parent", help="replacement parent issue ID")
    edit_parser.add_argument(
        "--blocked-by",
        action="append",
        default=None,
        dest="blocked_by",
        help="replacement blocker; repeat for several (replaces the whole list)",
    )
    edit_parser.set_defaults(handler=cmd_edit)

    comment_parser = subparsers.add_parser(
        "comment", help="append a dated, attributed comment to an issue"
    )
    comment_parser.add_argument("issue_id", metavar="ID", help="issue ID, e.g. OIT-1")
    comment_parser.add_argument(
        "--body", required=True, help="comment body, as markdown"
    )
    comment_parser.add_argument(
        "--author",
        help="who is commenting (default: %s, then USER)" % AUTHOR_ENV,
    )
    comment_parser.add_argument(
        "--date", help="override the comment date, YYYY-MM-DD (default: today)"
    )
    comment_parser.set_defaults(handler=cmd_comment)

    list_parser = subparsers.add_parser(
        "list", help="list issues, excluding closed ones by default"
    )
    list_parser.add_argument("--label", help="only issues carrying this label")
    list_parser.add_argument(
        "--state",
        choices=("open", "closed", "all"),
        help="only issues in this state (default: open)",
    )
    list_parser.add_argument(
        "--all", action="store_true", help="include closed issues, same as --state all"
    )
    list_parser.add_argument("--parent", help="only children of this issue ID")
    list_parser.add_argument("--assignee", help="only issues held by this assignee")
    list_parser.add_argument("--json", action="store_true", help="emit JSON")
    list_parser.set_defaults(handler=cmd_list)

    close_parser = subparsers.add_parser(
        "close", help="set an issue's state to closed, leaving its note in place"
    )
    close_parser.add_argument("issue_id", metavar="ID", help="issue ID, e.g. OIT-1")
    close_parser.set_defaults(handler=cmd_close)

    reopen_parser = subparsers.add_parser(
        "reopen", help="set a closed issue's state back to open and clear its closing date"
    )
    reopen_parser.add_argument("issue_id", metavar="ID", help="issue ID, e.g. OIT-1")
    reopen_parser.set_defaults(handler=cmd_reopen)

    archive_parser = subparsers.add_parser(
        "archive", help="move a closed issue's note from issues/ to archive/"
    )
    archive_parser.add_argument(
        "issue_id", nargs="?", metavar="ID", help="issue ID, e.g. OIT-1"
    )
    archive_parser.add_argument(
        "--closed",
        action="store_true",
        help="archive every closed issue still in issues/, in one invocation",
    )
    archive_parser.set_defaults(handler=cmd_archive)

    unarchive_parser = subparsers.add_parser(
        "unarchive", help="move an archived issue's note back to issues/"
    )
    unarchive_parser.add_argument("issue_id", metavar="ID", help="issue ID, e.g. OIT-1")
    unarchive_parser.set_defaults(handler=cmd_unarchive)

    label_parser = subparsers.add_parser(
        "label", help="add or remove an issue's labels"
    )
    label_subparsers = label_parser.add_subparsers(
        dest="label_command", metavar="<action>"
    )

    label_add_parser = label_subparsers.add_parser(
        "add", help="append labels, skipping any already present"
    )
    label_add_parser.add_argument("issue_id", metavar="ID", help="issue ID, e.g. OIT-1")
    label_add_parser.add_argument(
        "labels", nargs="+", metavar="LABEL", help="label to attach; repeat for several"
    )
    label_add_parser.set_defaults(handler=cmd_label_add)

    label_remove_parser = label_subparsers.add_parser(
        "remove", help="remove labels, ignoring any that are absent"
    )
    label_remove_parser.add_argument(
        "issue_id", metavar="ID", help="issue ID, e.g. OIT-1"
    )
    label_remove_parser.add_argument(
        "labels", nargs="+", metavar="LABEL", help="label to remove; repeat for several"
    )
    label_remove_parser.set_defaults(handler=cmd_label_remove)

    block_parser = subparsers.add_parser(
        "block", help="record that one issue must close before another can start"
    )
    block_parser.add_argument(
        "blocker", metavar="BLOCKER", help="issue ID that must close first"
    )
    block_parser.add_argument(
        "blocked", metavar="BLOCKED", help="issue ID held back until then"
    )
    block_parser.set_defaults(handler=cmd_block)

    unblock_parser = subparsers.add_parser(
        "unblock", help="remove a blocking edge; a no-op when it is absent"
    )
    unblock_parser.add_argument(
        "blocker", metavar="BLOCKER", help="issue ID that no longer blocks"
    )
    unblock_parser.add_argument(
        "blocked", metavar="BLOCKED", help="issue ID that stops being held back"
    )
    unblock_parser.set_defaults(handler=cmd_unblock)

    frontier_parser = subparsers.add_parser(
        "frontier",
        help="list the open, unblocked, unassigned children of a map or spec",
    )
    frontier_parser.add_argument(
        "--parent",
        required=True,
        metavar="ID",
        help="the parent issue ID, e.g. a map or a spec",
    )
    frontier_parser.add_argument(
        "--label", help="only children carrying this label"
    )
    frontier_parser.add_argument("--json", action="store_true", help="emit JSON")
    frontier_parser.set_defaults(handler=cmd_frontier)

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
            slug = args.repo_slug if args.repo_slug is not None else repo_root.name
            vault, tracker_root, config = resolve_tracker_root(
                repo_root, args.vault, args.trackers_dir, slug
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
