"""Acceptance tests for tracker configuration resolution."""

import json
import unittest
from pathlib import Path

from support import LOCAL_CONFIG_FILENAME, VAULT_ENV, VaultCase

REPO_ROOT = Path(__file__).resolve().parent.parent


class ConfigResolution(VaultCase):
    def test_tracker_root_resolves_from_parent_and_project_slug(self):
        self.init_tracker(trackers_dir="teams/trackers", repo_slug="service")

        result = self.run_cli("info", "--json", env={VAULT_ENV: str(self.vault)})

        self.assertEqual(result.returncode, 0, result)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["tracker_root"], "teams/trackers/service")
        self.assertEqual(payload["prefix"], "OIT")

    def test_vault_location_resolves_from_the_environment_variable(self):
        self.init_tracker()

        result = self.run_cli("info", "--json", env={VAULT_ENV: str(self.vault)})

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(json.loads(result.stdout)["prefix"], "OIT")

    def test_vault_location_resolves_from_the_machine_local_override(self):
        self.init_tracker()
        self.write_local_config(vault=str(self.vault))

        result = self.run_cli("info", "--json")

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(json.loads(result.stdout)["prefix"], "OIT")

    def test_environment_variable_wins_over_the_machine_local_override(self):
        self.init_tracker()
        other = self.base / "other-vault"
        (other / "tracker" / "repo").mkdir(parents=True)
        (other / "tracker" / "repo" / "index.md").write_text(
            "---\nprefix: OTHER\n---\n\n# OTHER\n", encoding="utf-8"
        )
        self.write_local_config(vault=str(self.vault))

        result = self.run_cli("info", "--json", env={VAULT_ENV: str(other)})

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(json.loads(result.stdout)["prefix"], "OTHER")

    def test_missing_vault_location_fails_loudly(self):
        self.init_tracker()

        result = self.run_cli("info", "--json")

        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn(VAULT_ENV, result.stderr)

    def test_missing_committed_config_fails_loudly(self):
        result = self.run_cli("info", "--json", env={VAULT_ENV: str(self.vault)})

        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn(".obsidian-issues.json", result.stderr)

    def test_legacy_literal_tracker_root_requires_explicit_reinitialization(self):
        (self.repo / ".obsidian-issues.json").write_text(
            json.dumps({"tracker_root": "tracker", "repo_slug": "repo"}),
            encoding="utf-8",
        )

        result = self.run_cli("info", "--json", env={VAULT_ENV: str(self.vault)})

        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("legacy 'tracker_root'", result.stderr)
        self.assertIn("--trackers-dir", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_info_never_prints_the_vault_absolute_path(self):
        self.init_tracker()

        result = self.run_cli("info", "--json", env={VAULT_ENV: str(self.vault)})

        self.assertEqual(result.returncode, 0, result)
        self.assertNotIn(str(self.vault), result.stdout)


class RepositoryOwnConfig(unittest.TestCase):
    """This repository's committed config must satisfy the contract its docs describe.

    Every other case here builds a disposable repo, so nothing caught the committed
    config drifting to the legacy `tracker_root` shape while the CLI moved on.
    """

    def test_committed_config_uses_trackers_dir_and_repo_slug(self):
        path = REPO_ROOT / ".obsidian-issues.json"
        self.assertTrue(path.is_file(), "%s is missing" % path)
        config = json.loads(path.read_text(encoding="utf-8"))

        self.assertEqual(set(config), {"trackers_dir", "repo_slug"})
        self.assertEqual(config["repo_slug"], "obsidian_issue_tracker")
        self.assertFalse(Path(config["trackers_dir"]).is_absolute())
        self.assertNotIn("..", Path(config["trackers_dir"]).parts)


class StartupRefusals(VaultCase):
    def test_a_parent_path_that_escapes_the_vault_is_refused(self):
        self.write_config(trackers_dir="../elsewhere")

        result = self.run_cli("info", "--json", env={VAULT_ENV: str(self.vault)})

        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("'..' traversal", result.stderr)

    def test_a_parent_path_that_is_absolute_is_refused(self):
        self.write_config(trackers_dir=str(self.base / "elsewhere"))

        result = self.run_cli("info", "--json", env={VAULT_ENV: str(self.vault)})

        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("absolute path", result.stderr)

    def test_windows_drive_paths_are_not_accepted_as_relative_tracker_directories(self):
        for trackers_dir in ("C:trackers", "C:\\trackers"):
            with self.subTest(trackers_dir=trackers_dir):
                self.write_config(trackers_dir=trackers_dir)
                result = self.run_cli(
                    "info", "--json", env={VAULT_ENV: str(self.vault)}
                )
                self.assertNotEqual(result.returncode, 0, result)
                self.assertEqual(result.stdout, "")

    def test_parent_path_dot_is_valid_but_the_project_root_must_have_an_index(self):
        self.write_config(trackers_dir=".")

        result = self.run_cli("info", "--json", env={VAULT_ENV: str(self.vault)})

        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("index note", result.stderr)

    def test_init_refuses_a_parent_path_that_escapes_without_writing(self):
        before = self.snapshot(self.vault)

        result = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--trackers-dir",
            "../elsewhere",
            "--prefix",
            "OIT",
        )

        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("'..' traversal", result.stderr)
        self.assertEqual(self.snapshot(self.vault), before, "nothing may be written")

    def test_the_cli_refuses_to_run_where_there_is_no_index_note(self):
        self.write_config(trackers_dir="tracker")
        (self.vault / "tracker" / "repo").mkdir(parents=True)

        result = self.run_cli("info", "--json", env={VAULT_ENV: str(self.vault)})

        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("index note", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_the_cli_refuses_when_the_project_root_does_not_exist(self):
        self.write_config(trackers_dir="tracker")

        result = self.run_cli("info", "--json", env={VAULT_ENV: str(self.vault)})

        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("index note", result.stderr)


class MachineLocalOverrideIsGitignored(VaultCase):
    def test_the_local_override_filename_is_the_gitignored_one(self):
        result = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--trackers-dir",
            "tracker",
            "--prefix",
            "OIT",
        )
        self.assertEqual(result.returncode, 0, result)
        ignored = (self.repo / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn(LOCAL_CONFIG_FILENAME, ignored)
