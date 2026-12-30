"""Acceptance tests for tracker-root confinement (tickets 01 and 08, ADR 0007)."""

import json
import os

from support import CONFIG_FILENAME, VAULT_ENV, VaultCase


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
            "--trackers-dir",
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
            "--trackers-dir",
            str(self.outside / "tracker"),
            "--prefix",
            "OIT",
        )

        self.assert_refused_and_nothing_written(result)
        self.assertIn("absolute path", result.stderr)
        self.assertEqual(self.snapshot(self.vault), before)

    def test_empty_and_windows_drive_parent_paths_are_refused_before_any_write(self):
        for trackers_dir in ("", "   ", "C:trackers", "C:\\trackers"):
            with self.subTest(trackers_dir=trackers_dir):
                before_vault = self.snapshot(self.vault)
                before_repo = self.snapshot(self.repo)
                result = self.run_cli(
                    "init",
                    "--vault",
                    str(self.vault),
                    "--trackers-dir",
                    trackers_dir,
                    "--prefix",
                    "OIT",
                )
                self.assertNotEqual(result.returncode, 0, result)
                self.assertEqual(result.stdout, "")
                self.assertEqual(self.snapshot(self.vault), before_vault)
                self.assertEqual(self.snapshot(self.repo), before_repo)

    def test_invalid_repo_slugs_are_refused_before_any_write(self):
        for slug in (
            "",
            "../outside",
            "/absolute",
            "nested/project",
            "C:\\outside",
            "CON",
            "folder.",
        ):
            with self.subTest(slug=slug):
                before_vault = self.snapshot(self.vault)
                before_repo = self.snapshot(self.repo)
                result = self.run_cli(
                    "init",
                    "--vault",
                    str(self.vault),
                    "--trackers-dir",
                    "trackers",
                    "--repo-slug",
                    slug,
                    "--prefix",
                    "OIT",
                )
                self.assertNotEqual(result.returncode, 0, result)
                self.assertEqual(result.stdout, "")
                self.assertEqual(self.snapshot(self.vault), before_vault)
                self.assertEqual(self.snapshot(self.repo), before_repo)

    def test_a_symlinked_project_root_escaping_its_parent_is_refused(self):
        parent = self.vault / "trackers"
        parent.mkdir()
        other_project = self.vault / "other-project"
        other_project.mkdir()
        os.symlink(other_project, parent / "repo")
        before_vault = self.snapshot(self.vault)
        before_outside = self.snapshot(self.outside)
        before_repo = self.snapshot(self.repo)

        result = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--trackers-dir",
            "trackers",
            "--prefix",
            "OIT",
        )

        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("symlink", result.stderr)
        self.assertEqual(self.snapshot(self.vault), before_vault)
        self.assertEqual(self.snapshot(self.outside), before_outside)
        self.assertEqual(self.snapshot(self.repo), before_repo)

    def test_a_symlink_resolving_outside_the_root_is_refused(self):
        os.symlink(self.outside, self.vault / "link")
        before = self.snapshot(self.vault)

        result = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--trackers-dir",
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
        self.write_config(trackers_dir="link/tracker")

        result = self.run_cli("info", "--json", env={VAULT_ENV: str(self.vault)})

        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("outside the tracker root", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_an_absolute_tracker_root_in_the_config_is_refused(self):
        self.write_config(trackers_dir=str(self.outside / "tracker"))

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
            "--trackers-dir",
            "tracker",
            "--prefix",
            "OIT",
        )
        self.assertEqual(result.returncode, 0, result)

        root = self.vault / "tracker" / self.repo.name
        (root / "issues").rmdir()
        os.symlink(outside, root / "issues")
        before = self.snapshot(outside)

        second = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--trackers-dir",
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
    added later is swept without anyone remembering to add it here. Each command
    is driven against two families of escape:

    - a tracker whose own path it must resolve (`issues/`, `archive/`, or
      `index.md`) replaced by a symlink pointing out of the root, and
    - a tracker root that is itself a `..` traversal or an absolute path.

    The symlinked-path family is what proves the chokepoint rather than the ID
    lookup: the escaping folder holds a real copy of the tracker's notes, so a
    command that bypassed `resolve_within` would find its issue and write outside
    the root instead of failing on an unknown ID. `commands` resolves no tracker
    path at all, so it is asserted to succeed with no tracker configured.
    """

    #: command -> the tracker paths it must resolve. `commands` touches none.
    SURFACES = {
        "archive": ["archive"],
        "block": ["issues"],
        "close": ["issues"],
        "commands": [],
        "comment": ["issues"],
        "create": ["issues"],
        "edit": ["issues"],
        "frontier": ["issues"],
        "init": ["issues"],
        "info": ["index.md"],
        "label add": ["issues"],
        "label remove": ["issues"],
        "list": ["issues"],
        "reopen": ["issues"],
        "unarchive": ["issues"],
        "unblock": ["issues"],
        "view": ["issues"],
    }

    #: command -> argv template. `{map}` and `{blocked}` are real issue IDs, so
    #: the command reaches its path instead of stopping at an unknown ID.
    ARGUMENTS = {
        "archive": ["{blocked}"],
        "block": ["{map}", "{blocked}"],
        "close": ["{map}"],
        "commands": [],
        "comment": ["{map}", "--body", "a comment"],
        "create": ["--title", "an issue"],
        "edit": ["{map}", "--title", "a title"],
        "frontier": ["--parent", "{map}"],
        "init": [
            "--vault",
            "{vault}",
            "--trackers-dir",
            "tracker",
            "--prefix",
            "OIT",
        ],
        "info": [],
        "label add": ["{map}", "another-label"],
        "label remove": ["{map}", "a-label"],
        "list": [],
        "reopen": ["{blocked}"],
        "unarchive": ["{blocked}"],
        "unblock": ["{map}", "{blocked}"],
        "view": ["{map}"],
    }

    def fresh_case(self, name):
        """A fresh vault, repo, and outside folder per command, so nothing leaks."""
        base = self.base / name.replace(" ", "-")
        vault = base / "vault"
        vault.mkdir(parents=True)
        repo = base / "repo"
        repo.mkdir()
        outside = base / "outside"
        outside.mkdir()
        return vault, repo, outside

    def prepare(self, command, vault, repo):
        """Build a tracker in the state `command` needs, and return it with its IDs."""
        env = {VAULT_ENV: str(vault)}

        def cli(*argv):
            result = self.run_cli(*argv, cwd=repo, env=env)
            self.assertEqual(result.returncode, 0, result)
            return result.stdout.strip()

        cli(
            "init",
            "--vault",
            str(vault),
            "--trackers-dir",
            "tracker",
            "--prefix",
            "OIT",
            "--created",
            "2026-12-28",
        )
        map_id = cli(
            "create",
            "--title",
            "The map",
            "--label",
            "wayfinder:map",
            "--label",
            "a-label",
        )
        blocked_id = cli("create", "--title", "The blocked")
        cli("create", "--title", "The child", "--parent", map_id)
        cli("close", blocked_id)
        cli("block", map_id, blocked_id)
        if command == "unarchive":
            cli("archive", blocked_id)
        return vault / "tracker" / "repo", env, {"map": map_id, "blocked": blocked_id}

    def argv_for(self, command, ids, vault):
        return command.split() + [
            part.format(vault=str(vault), **ids) for part in self.ARGUMENTS[command]
        ]

    def escape(self, root, relative, outside):
        """Move one tracker path outside the root and symlink it back in."""
        source = root / relative
        target = outside / source.name
        source.rename(target)
        os.symlink(target, source)
        return target

    def test_every_command_refuses_an_escaping_symlinked_path(self):
        for command, surfaces in sorted(self.SURFACES.items()):
            for relative in surfaces:
                with self.subTest(command=command, path=relative):
                    vault, repo, outside = self.fresh_case(command)
                    root, env, ids = self.prepare(command, vault, repo)
                    self.escape(root, relative, outside)
                    before_root = self.snapshot(root)
                    before_outside = self.snapshot(outside)
                    before_repo = self.snapshot(repo)

                    result = self.run_cli(
                        *self.argv_for(command, ids, vault), cwd=repo, env=env
                    )

                    self.assertNotEqual(result.returncode, 0, result)
                    self.assertEqual(result.stdout, "", result)
                    self.assertIn("outside the tracker root", result.stderr)
                    self.assertEqual(
                        self.snapshot(root), before_root, "nothing may be written"
                    )
                    self.assertEqual(
                        self.snapshot(outside),
                        before_outside,
                        "nothing may be written outside the tracker root",
                    )
                    self.assertEqual(
                        self.snapshot(repo), before_repo, "nothing may be written"
                    )

    def sweep_tracker_root(self, escape, reason):
        """Drive every command against a tracker root that is itself an escape."""
        for command in sorted(self.ARGUMENTS):
            with self.subTest(command=command, escape=escape):
                vault, repo, outside = self.fresh_case(command)
                env = {VAULT_ENV: str(vault)}

                if command == "commands":
                    result = self.run_cli("commands", cwd=repo, env=env)

                    self.assertEqual(result.returncode, 0, result)
                    self.assertIn("init", result.stdout.splitlines())
                    continue

                if command == "init":
                    argv = [
                        "init",
                        "--vault",
                        str(vault),
                        "--trackers-dir",
                        escape,
                        "--prefix",
                        "OIT",
                    ]
                else:
                    (repo / CONFIG_FILENAME).write_text(
                        json.dumps({"trackers_dir": escape, "repo_slug": "repo"}), encoding="utf-8"
                    )
                    argv = command.split() + [
                        part.format(vault=str(vault), map="OIT-1", blocked="OIT-2")
                        for part in self.ARGUMENTS[command]
                    ]

                before_repo = self.snapshot(repo)
                before_outside = self.snapshot(outside)

                result = self.run_cli(*argv, cwd=repo, env=env)

                self.assertNotEqual(result.returncode, 0, result)
                self.assertEqual(result.stdout, "", result)
                self.assertIn(reason, result.stderr)
                self.assertEqual(
                    self.snapshot(outside),
                    before_outside,
                    "nothing may be written outside the tracker root",
                )
                self.assertEqual(
                    self.snapshot(repo), before_repo, "nothing may be written"
                )

    def sweep_invalid_repo_slug(self, slug):
        for command in sorted(self.ARGUMENTS):
            with self.subTest(command=command, slug=slug):
                vault, repo, outside = self.fresh_case(command)
                env = {VAULT_ENV: str(vault)}
                if command == "commands":
                    result = self.run_cli("commands", cwd=repo, env=env)
                    self.assertEqual(result.returncode, 0, result)
                    continue
                if command == "init":
                    argv = [
                        "init",
                        "--vault",
                        str(vault),
                        "--trackers-dir",
                        "trackers",
                        "--repo-slug",
                        slug,
                        "--prefix",
                        "OIT",
                    ]
                else:
                    (repo / CONFIG_FILENAME).write_text(
                        json.dumps({"trackers_dir": "trackers", "repo_slug": slug}),
                        encoding="utf-8",
                    )
                    argv = command.split() + [
                        part.format(vault=str(vault), map="OIT-1", blocked="OIT-2")
                        for part in self.ARGUMENTS[command]
                    ]
                before_repo = self.snapshot(repo)
                before_vault = self.snapshot(vault)
                before_outside = self.snapshot(outside)
                result = self.run_cli(*argv, cwd=repo, env=env)
                self.assertNotEqual(result.returncode, 0, result)
                self.assertEqual(result.stdout, "", result)
                self.assertIn("one relative path component", result.stderr)
                self.assertEqual(self.snapshot(repo), before_repo)
                self.assertEqual(self.snapshot(vault), before_vault)
                self.assertEqual(self.snapshot(outside), before_outside)

    def test_the_sweep_covers_every_registered_command(self):
        result = self.run_cli("commands")

        self.assertEqual(result.returncode, 0, result)
        registered = set(result.stdout.splitlines())
        self.assertEqual(
            set(self.ARGUMENTS),
            registered,
            "the sweep must cover exactly the CLI's command table",
        )
        self.assertEqual(
            set(self.SURFACES),
            registered,
            "every command must declare the tracker paths it resolves",
        )
        for command, surfaces in self.SURFACES.items():
            for relative in surfaces:
                self.assertIn(
                    relative,
                    ("issues", "archive", "index.md"),
                    "%s declares an unknown tracker path" % command,
                )

    def test_commands_resolves_no_tracker_path(self):
        self.assertEqual(self.SURFACES["commands"], [])

    def test_every_command_refuses_a_traversal_tracker_root(self):
        self.sweep_tracker_root("../outside/tracker", "'..' traversal")

    def test_every_command_refuses_an_absolute_tracker_parent(self):
        self.sweep_tracker_root(str(self.base / "outside" / "tracker"), "absolute path")

    def test_every_command_refuses_a_traversal_repo_slug(self):
        self.sweep_invalid_repo_slug("../outside")

    def test_every_command_refuses_an_absolute_repo_slug(self):
        self.sweep_invalid_repo_slug("/outside")
