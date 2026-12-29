"""Acceptance tests for parser selection and the shipped CLI's stdlib-only import set (ticket 07)."""

import json
import subprocess

from support import (
    PARSER_ENV,
    PYYAML_AVAILABLE,
    PYTHON,
    SCRIPT,
    VAULT_ENV,
    VaultCase,
)

IMPORT_PROBE = """
import importlib.util
import json
import sys

before = set(sys.modules)
spec = importlib.util.spec_from_file_location("obsidian_issues", %r)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
allowed = set(sys.stdlib_module_names) | {"obsidian_issues", "sitecustomize", "__main__"}
extra = sorted({name.split(".")[0] for name in set(sys.modules) - before} - allowed)
print(json.dumps(extra))
"""


class ParserSelection(VaultCase):
    def setUp(self):
        super().setUp()
        self.init_tracker()

    def test_pyyaml_is_used_when_importable(self):
        if not PYYAML_AVAILABLE:
            self.skipTest("PyYAML is not importable in this interpreter")

        result = self.run_cli("info", "--json", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(json.loads(result.stdout)["parser"], "pyyaml")

    def test_the_subset_parser_is_used_when_pyyaml_is_absent(self):
        result = self.run_cli(
            "info", "--json", env=dict(self.block_pyyaml(), **self.cli_env)
        )

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(json.loads(result.stdout)["parser"], "subset")

    def test_the_environment_variable_forces_pyyaml(self):
        if not PYYAML_AVAILABLE:
            self.skipTest("PyYAML is not importable in this interpreter")

        result = self.run_cli(
            "info", "--json", env=dict(self.cli_env, **{PARSER_ENV: "pyyaml"})
        )

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(json.loads(result.stdout)["parser"], "pyyaml")

    def test_the_environment_variable_forces_subset(self):
        result = self.run_cli(
            "info", "--json", env=dict(self.cli_env, **{PARSER_ENV: "subset"})
        )

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(json.loads(result.stdout)["parser"], "subset")

    def test_forcing_pyyaml_without_pyyaml_fails_loudly(self):
        result = self.run_cli(
            "info",
            "--json",
            env=dict(self.block_pyyaml(), **self.cli_env, **{PARSER_ENV: "pyyaml"}),
        )

        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("PyYAML", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_an_unknown_parser_selection_is_refused(self):
        result = self.run_cli(
            "info", "--json", env=dict(self.cli_env, **{PARSER_ENV: "nonsense"})
        )

        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn(PARSER_ENV, result.stderr)
        self.assertEqual(result.stdout, "")


class StandardLibraryOnlyImports(VaultCase):
    def test_the_cli_runs_with_pyyaml_unimportable(self):
        self.init_tracker()

        result = self.run_cli(
            "info", "--json", env=dict(self.block_pyyaml(), **self.cli_env)
        )

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(json.loads(result.stdout)["prefix"], "OIT")

    def test_create_and_view_work_with_pyyaml_unimportable(self):
        self.init_tracker()
        environ = dict(self.block_pyyaml(), **self.cli_env)

        created = self.run_cli(
            "create", "--title", "No PyYAML here", "--label", "needs-triage", env=environ
        )
        self.assertEqual(created.returncode, 0, created)
        self.assertEqual(created.stdout.strip(), "OIT-1")

        viewed = self.run_cli("view", "OIT-1", "--json", env=environ)

        self.assertEqual(viewed.returncode, 0, viewed)
        issue = json.loads(viewed.stdout)
        self.assertEqual(issue["title"], "No PyYAML here")
        self.assertEqual(issue["labels"], ["needs-triage"])

    def test_importing_the_module_loads_nothing_outside_the_standard_library(self):
        completed = subprocess.run(
            [PYTHON, "-c", IMPORT_PROBE % str(SCRIPT)],
            env=self.block_pyyaml(),
            capture_output=True,
            text=True,
        )

        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(json.loads(completed.stdout), [])
