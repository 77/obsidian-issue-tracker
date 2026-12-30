"""Shared harness for the obsidian-issues acceptance suite.

Every test drives the real CLI as a subprocess against a throwaway vault in a
temporary directory. Nothing here imports the module under test, so the suite
can only observe the file contract: exit code, stdout, stderr, and files on disk.
The one place the suite loads the module (`tests/test_parser.py`'s import probe)
does so in a separate subprocess, so this harness still never sees its internals.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "skills" / "setup-obsidian-issue-tracker" / "scripts" / "obsidian_issues.py"

# The interpreter every CLI subprocess runs on. OBSIDIAN_ISSUES_TEST_PYTHON pins it
# so CI can test a specific version instead of whatever /usr/bin/python3 happens to be.
_CANDIDATE = Path("/usr/bin/python3")
PYTHON = (
    os.environ.get("OBSIDIAN_ISSUES_TEST_PYTHON")
    or (str(_CANDIDATE) if _CANDIDATE.exists() else sys.executable)
)

CONFIG_FILENAME = ".obsidian-issues.json"
LOCAL_CONFIG_FILENAME = ".obsidian-issues.local.json"
VAULT_ENV = "OBSIDIAN_ISSUES_VAULT"
PARSER_ENV = "OBSIDIAN_ISSUES_PARSER"

BLOCKED_MODULE_HOOK = '''\
"""Make PyYAML unimportable for one CLI run, so the stdlib-only claim is provable."""

import sys


class _BlockPyYaml:
    def find_spec(self, name, path=None, target=None):
        if name == "yaml" or name.startswith("yaml."):
            raise ImportError("PyYAML is blocked for this test run")
        return None


sys.meta_path.insert(0, _BlockPyYaml())
'''


def _pyyaml_is_importable():
    completed = subprocess.run(
        [PYTHON, "-c", "import yaml"], capture_output=True, text=True
    )
    return completed.returncode == 0


PYYAML_AVAILABLE = _pyyaml_is_importable()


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


def json_of(result):
    """Parse one CLI run's stdout as JSON, so a test never repeats the import."""
    return json.loads(result.stdout)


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

    def block_pyyaml(self):
        """Environment in which `import yaml` raises, via a sitecustomize on PYTHONPATH."""
        blocker = self.base / "no-pyyaml"
        blocker.mkdir(exist_ok=True)
        (blocker / "sitecustomize.py").write_text(BLOCKED_MODULE_HOOK, encoding="utf-8")
        environ = {
            key: value for key, value in self.env.items() if key != "PYTHONPATH"
        }
        environ["PYTHONPATH"] = str(blocker)
        return environ

    def init_tracker(self, prefix="OIT", trackers_dir="tracker", repo_slug=None):
        """Create a tracker in the throwaway vault and return its project root."""
        args = [
            "init",
            "--vault",
            str(self.vault),
            "--trackers-dir",
            trackers_dir,
            "--prefix",
            prefix,
            "--created",
            "2026-12-28",
        ]
        if repo_slug is not None:
            args.extend(("--repo-slug", repo_slug))
        result = self.run_cli(*args)
        self.assertEqual(result.returncode, 0, result)
        return self.vault / trackers_dir / (repo_slug or self.repo.name)

    def write_config(self, **payload):
        payload.setdefault("repo_slug", self.repo.name)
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
