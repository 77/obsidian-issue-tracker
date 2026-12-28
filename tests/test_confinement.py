"""Acceptance tests for tracker-root confinement (tickets 01 and 08, ADR 0007)."""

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


class EveryCommandRefusesAnEscapingPath(VaultCase):
    """The confinement sweep: every registered command, every escape, refused.

    The command list is read from the CLI's own `commands` output, so a command
    added later is swept without anyone remembering to add it here. Only the argv
    template per command is written by hand, because required arguments cannot be
    derived from a command name; `test_the_sweep_covers_every_registered_command`
    fails when the two disagree, so a new command cannot slip past the sweep.
    """

    #: command -> argv template. `{escape}` is the escaping path under test and
    #: `{vault}` the throwaway vault. Commands that name nothing inside the
    #: tracker (`commands`, `info`, `create`, `list`) get the escaping path as an
    #: unexpected positional: the assertion there is that the surface rejects it
    #: outright instead of quietly ignoring it.
    ARGUMENTS = {
        "archive": ["{escape}"],
        "block": ["{escape}", "{escape}"],
        "close": ["{escape}"],
        "commands": ["{escape}"],
        "comment": ["{escape}", "--body", "a comment"],
        "create": ["--title", "an issue", "{escape}"],
        "edit": ["{escape}", "--title", "a title"],
        "frontier": ["--map", "{escape}"],
        "init": [
            "--vault",
            "{vault}",
            "--tracker-root",
            "{escape}",
            "--prefix",
            "OIT",
        ],
        "info": ["{escape}"],
        "label add": ["{escape}", "a-label"],
        "label remove": ["{escape}", "a-label"],
        "list": ["{escape}"],
        "reopen": ["{escape}"],
        "unarchive": ["{escape}"],
        "unblock": ["{escape}", "{escape}"],
        "view": ["{escape}"],
    }

    def setUp(self):
        super().setUp()
        self.outside = self.base / "outside"
        self.outside.mkdir()
        os.symlink(self.outside, self.vault / "link")
        self.init_tracker()
        seeded = self.run_cli(
            "create", "--title", "A seeded issue", env=self.cli_env
        )
        self.assertEqual(seeded.returncode, 0, seeded)

    def escapes(self):
        """The three escapes, each with the refusal reason the chokepoint gives."""
        return {
            "traversal": ("../outside/evil", "'..' traversal"),
            "absolute": (str(self.outside / "evil"), "absolute path"),
            "symlink": ("link/evil", "outside the tracker root"),
        }

    def sweep(self, kind):
        escape, reason = self.escapes()[kind]
        for command, template in sorted(self.ARGUMENTS.items()):
            with self.subTest(command=command, escape=kind):
                argv = command.split() + [
                    part.format(escape=escape, vault=str(self.vault))
                    for part in template
                ]
                before_vault = self.snapshot(self.vault)
                before_outside = self.snapshot(self.outside)
                before_repo = self.snapshot(self.repo)

                result = self.run_cli(*argv, env=self.cli_env)

                self.assertNotEqual(result.returncode, 0, result)
                self.assertEqual(result.stdout, "", result)
                self.assertTrue(result.stderr.strip(), "a refusal must explain itself")
                self.assertEqual(
                    self.snapshot(self.vault), before_vault, "nothing may be written"
                )
                self.assertEqual(
                    self.snapshot(self.outside),
                    before_outside,
                    "nothing may be written outside the tracker root",
                )
                self.assertEqual(
                    self.snapshot(self.repo), before_repo, "nothing may be written"
                )
                if command == "init":
                    # `init` is the one command whose slot is a real path, so it is
                    # where the chokepoint's three branches are proven to fire.
                    self.assertIn(reason, result.stderr)

    def test_the_sweep_covers_every_registered_command(self):
        result = self.run_cli("commands")

        self.assertEqual(result.returncode, 0, result)
        registered = set(result.stdout.splitlines())
        self.assertEqual(
            set(self.ARGUMENTS),
            registered,
            "the sweep must cover exactly the CLI's command table",
        )
        for command, template in self.ARGUMENTS.items():
            self.assertIn("{escape}", template, "%s is not swept" % command)

    def test_every_command_refuses_a_traversal_path(self):
        self.sweep("traversal")

    def test_every_command_refuses_an_absolute_path_outside_the_root(self):
        self.sweep("absolute")

    def test_every_command_refuses_a_symlink_pointing_out(self):
        self.sweep("symlink")
