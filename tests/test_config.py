"""Acceptance tests for tracker configuration resolution (ticket 01)."""

import json

from support import LOCAL_CONFIG_FILENAME, VAULT_ENV, VaultCase


class ConfigResolution(VaultCase):
    def init_tracker(self, tracker_root="tracker", prefix="OIT"):
        result = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--tracker-root",
            tracker_root,
            "--prefix",
            prefix,
        )
        self.assertEqual(result.returncode, 0, result)
        return result

    def test_tracker_root_resolves_from_the_committed_config_file(self):
        self.init_tracker()

        result = self.run_cli("info", "--json", env={VAULT_ENV: str(self.vault)})

        self.assertEqual(result.returncode, 0, result)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["tracker_root"], "tracker")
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
        (other / "tracker").mkdir(parents=True)
        (other / "tracker" / "index.md").write_text(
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

    def test_info_never_prints_the_vault_absolute_path(self):
        self.init_tracker()

        result = self.run_cli("info", "--json", env={VAULT_ENV: str(self.vault)})

        self.assertEqual(result.returncode, 0, result)
        self.assertNotIn(str(self.vault), result.stdout)


class StartupRefusals(VaultCase):
    def test_a_tracker_root_that_resolves_to_the_vault_root_is_refused(self):
        self.write_config(tracker_root=".")

        result = self.run_cli("info", "--json", env={VAULT_ENV: str(self.vault)})

        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("vault root", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_a_tracker_root_that_escapes_the_vault_is_refused(self):
        self.write_config(tracker_root="../elsewhere")

        result = self.run_cli("info", "--json", env={VAULT_ENV: str(self.vault)})

        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("'..' traversal", result.stderr)

    def test_init_refuses_a_tracker_root_that_resolves_to_the_vault_root(self):
        before = self.snapshot(self.vault)

        result = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--tracker-root",
            ".",
            "--prefix",
            "OIT",
        )

        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("vault root", result.stderr)
        self.assertEqual(self.snapshot(self.vault), before, "nothing may be written")

    def test_the_cli_refuses_to_run_where_there_is_no_index_note(self):
        self.write_config(tracker_root="tracker")
        (self.vault / "tracker").mkdir()

        result = self.run_cli("info", "--json", env={VAULT_ENV: str(self.vault)})

        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("index note", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_the_cli_refuses_when_the_tracker_root_does_not_exist(self):
        self.write_config(tracker_root="tracker")

        result = self.run_cli("info", "--json", env={VAULT_ENV: str(self.vault)})

        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("index note", result.stderr)


class MachineLocalOverrideIsGitignored(VaultCase):
    def test_the_local_override_filename_is_the_gitignored_one(self):
        result = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--tracker-root",
            "tracker",
            "--prefix",
            "OIT",
        )
        self.assertEqual(result.returncode, 0, result)
        ignored = (self.repo / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn(LOCAL_CONFIG_FILENAME, ignored)
