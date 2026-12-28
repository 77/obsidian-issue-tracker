"""Shared harness for the obsidian-issues acceptance suite.

Every test drives the real CLI as a subprocess against a throwaway vault in a
temporary directory. Nothing here imports the module under test, so the suite
can only observe the file contract: exit code, stdout, stderr, and files on disk.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "obsidian_issues.py"

_CANDIDATE = Path("/usr/bin/python3")
PYTHON = str(_CANDIDATE) if _CANDIDATE.exists() else sys.executable

CONFIG_FILENAME = ".obsidian-issues.json"
LOCAL_CONFIG_FILENAME = ".obsidian-issues.local.json"
VAULT_ENV = "OBSIDIAN_ISSUES_VAULT"
PARSER_ENV = "OBSIDIAN_ISSUES_PARSER"


class CliResult:
    """The observable result of one CLI invocation."""

    def __init__(self, completed):
        self.returncode = completed.returncode
        self.stdout = completed.stdout
        self.stderr = completed.stderr

    def __repr__(self):
        return "CliResult(rc=%r, stdout=%r, stderr=%r)" % (
            self.returncode,
            self.stdout,
            self.stderr,
        )


class VaultCase(unittest.TestCase):
    """A test case with a throwaway vault, a throwaway repo, and a clean env."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name).resolve()
        self.vault = self.base / "vault"
        self.vault.mkdir()
        self.repo = self.base / "repo"
        self.repo.mkdir()
        # Strip inherited OBSIDIAN_ISSUES_* so a developer's shell cannot leak in.
        self.env = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith("OBSIDIAN_ISSUES_")
        }

    def run_cli(self, *args, cwd=None, env=None):
        environ = dict(self.env)
        if env:
            environ.update(env)
        completed = subprocess.run(
            [PYTHON, str(SCRIPT), *args],
            cwd=str(cwd or self.repo),
            env=environ,
            capture_output=True,
            text=True,
        )
        return CliResult(completed)

    @property
    def cli_env(self):
        """Environment that points the CLI at this case's throwaway vault."""
        return {VAULT_ENV: str(self.vault)}

    def init_tracker(self, prefix="OIT", tracker_root="tracker"):
        """Create a tracker in the throwaway vault and return its root."""
        result = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--tracker-root",
            tracker_root,
            "--prefix",
            prefix,
            "--created",
            "2026-12-28",
        )
        self.assertEqual(result.returncode, 0, result)
        return self.vault / tracker_root

    def write_config(self, **payload):
        path = self.repo / CONFIG_FILENAME
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        return path

    def write_local_config(self, **payload):
        path = self.repo / LOCAL_CONFIG_FILENAME
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        return path

    def snapshot(self, root):
        """Map every path under root to its bytes, so 'nothing written' is provable."""
        root = Path(root)
        entries = {}
        for path in sorted(root.rglob("*")):
            relative = path.relative_to(root).as_posix()
            if path.is_symlink():
                entries[relative] = ("symlink", os.readlink(path))
            elif path.is_dir():
                entries[relative] = ("dir", b"")
            else:
                entries[relative] = ("file", path.read_bytes())
        return entries
