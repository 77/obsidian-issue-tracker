"""Acceptance tests for tracker-root confinement (ticket 01, ADR 0007)."""

import os

from support import VAULT_ENV, VaultCase


class InitRefusesEscapingTrackerRoots(VaultCase):
    def setUp(self):
        super().setUp()
        self.outside = self.base / "outside"
        self.outside.mkdir()

    def assert_refused_and_nothing_written(self, result):
        self.assertNotEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout, "")
        self.assertTrue(result.stderr.strip(), "a refusal must explain itself")
        self.assertEqual(self.snapshot(self.outside), {}, "nothing may be written outside")

    def test_traversal_is_refused(self):
        before = self.snapshot(self.vault)

        result = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--tracker-root",
            "../outside/tracker",
            "--prefix",
            "OIT",
        )

        self.assert_refused_and_nothing_written(result)
        self.assertEqual(self.snapshot(self.vault), before)

    def test_an_absolute_path_outside_the_root_is_refused(self):
        before = self.snapshot(self.vault)

        result = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--tracker-root",
            str(self.outside / "tracker"),
            "--prefix",
            "OIT",
        )

        self.assert_refused_and_nothing_written(result)
        self.assertIn("absolute path", result.stderr)
        self.assertEqual(self.snapshot(self.vault), before)

    def test_a_symlink_resolving_outside_the_root_is_refused(self):
        os.symlink(self.outside, self.vault / "link")
        before = self.snapshot(self.vault)

        result = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--tracker-root",
            "link/tracker",
            "--prefix",
            "OIT",
        )

        self.assert_refused_and_nothing_written(result)
        self.assertIn("outside the tracker root", result.stderr)
        self.assertEqual(self.snapshot(self.vault), before)


class StartupRefusesEscapingTrackerRoots(VaultCase):
    def setUp(self):
        super().setUp()
        self.outside = self.base / "outside"
        self.outside.mkdir()

    def test_a_symlinked_tracker_root_that_escapes_is_refused(self):
        os.symlink(self.outside, self.vault / "link")
        self.write_config(tracker_root="link/tracker")

        result = self.run_cli("info", "--json", env={VAULT_ENV: str(self.vault)})

        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("outside the tracker root", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_an_absolute_tracker_root_in_the_config_is_refused(self):
        self.write_config(tracker_root=str(self.outside / "tracker"))

        result = self.run_cli("info", "--json", env={VAULT_ENV: str(self.vault)})

        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("absolute path", result.stderr)


class WritesInsideTheRootAreRefusedWhenTheyEscape(VaultCase):
    def test_a_symlinked_subfolder_pointing_out_is_refused(self):
        outside = self.base / "outside"
        outside.mkdir()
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

        root = self.vault / "tracker"
        (root / "issues").rmdir()
        os.symlink(outside, root / "issues")
        before = self.snapshot(outside)

        second = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--tracker-root",
            "tracker",
            "--prefix",
            "OIT",
        )

        self.assertNotEqual(second.returncode, 0, second)
        self.assertIn("outside the tracker root", second.stderr)
        self.assertEqual(self.snapshot(outside), before, "nothing may be written outside")
