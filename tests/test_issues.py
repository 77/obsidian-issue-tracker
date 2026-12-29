"""Acceptance tests for `create`, `view`, and `list` (ticket 02)."""

from support import VaultCase, json_of


class CreateWritesAnIssueNote(VaultCase):
    def setUp(self):
        super().setUp()
        self.root = self.init_tracker()

    def test_create_writes_a_note_and_prints_its_id(self):
        result = self.run_cli(
            "create",
            "--title",
            "Capture the thing",
            "--body",
            "It broke on the second run.",
            env=self.cli_env,
        )

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout.strip(), "OIT-1")
        note = self.root / "issues" / "OIT-1.md"
        self.assertTrue(note.is_file(), "the issue note was not written")
        text = note.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\n"), text)
        self.assertIn("id: OIT-1", text)
        self.assertIn("title: Capture the thing", text)
        self.assertIn("state: open", text)
        self.assertIn("It broke on the second run.", text)

    def test_create_records_the_full_frontmatter_schema(self):
        result = self.run_cli(
            "create",
            "--title",
            "Schema check",
            "--body",
            "Body.",
            env=self.cli_env,
        )
        self.assertEqual(result.returncode, 0, result)

        view = self.run_cli("view", "OIT-1", "--json", env=self.cli_env)

        self.assertEqual(view.returncode, 0, view)
        issue = json_of(view)
        self.assertEqual(issue["id"], "OIT-1")
        self.assertEqual(issue["title"], "Schema check")
        self.assertEqual(issue["state"], "open")
        self.assertEqual(issue["labels"], [])
        self.assertRegex(issue["created"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertRegex(issue["updated"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertIsNone(issue["closed"])
        self.assertIsNone(issue["parent"])
        self.assertEqual(issue["blocked_by"], [])
        self.assertIsNone(issue["assignee"])

    def test_create_writes_exactly_the_ten_frontmatter_properties(self):
        result = self.run_cli(
            "create",
            "--title",
            "Schema check",
            "--body",
            "Body.",
            env=self.cli_env,
        )
        self.assertEqual(result.returncode, 0, result)

        note = self.root / "issues" / "OIT-1.md"
        frontmatter = note.read_text(encoding="utf-8").split("---\n", 2)[1]
        keys = [
            line.split(":", 1)[0]
            for line in frontmatter.splitlines()
            if line and not line.startswith("- ")
        ]

        self.assertEqual(
            sorted(keys),
            sorted(
                [
                    "id",
                    "title",
                    "state",
                    "labels",
                    "created",
                    "updated",
                    "closed",
                    "parent",
                    "blocked_by",
                    "assignee",
                ]
            ),
        )
        self.assertNotIn("archived", keys)


class CreateTakesMetadataInOneInvocation(VaultCase):
    def setUp(self):
        super().setUp()
        self.root = self.init_tracker()

    def test_create_accepts_labels_parent_blockers_and_assignee(self):
        parent = self.run_cli("create", "--title", "The map", env=self.cli_env)
        self.assertEqual(parent.returncode, 0, parent)
        blocker = self.run_cli("create", "--title", "The blocker", env=self.cli_env)
        self.assertEqual(blocker.returncode, 0, blocker)

        result = self.run_cli(
            "create",
            "--title",
            "Child work",
            "--body",
            "Do the thing.",
            "--label",
            "ready-for-agent",
            "--label",
            "wayfinder:map",
            "--parent",
            "OIT-1",
            "--blocked-by",
            "OIT-2",
            "--assignee",
            "david",
            env=self.cli_env,
        )

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout.strip(), "OIT-3")
        view = self.run_cli("view", "OIT-3", "--json", env=self.cli_env)
        self.assertEqual(view.returncode, 0, view)
        issue = json_of(view)
        self.assertEqual(issue["labels"], ["ready-for-agent", "wayfinder:map"])
        self.assertEqual(issue["parent"], "OIT-1")
        self.assertEqual(issue["blocked_by"], ["OIT-2"])
        self.assertEqual(issue["assignee"], "david")
        self.assertEqual(issue["body"], "Do the thing.")

    def test_create_refuses_an_empty_title(self):
        result = self.run_cli("create", "--title", "   ", env=self.cli_env)

        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("title", result.stderr)
        self.assertEqual(list((self.root / "issues").glob("*.md")), [])


class IssueIdAllocation(VaultCase):
    def setUp(self):
        super().setUp()
        self.root = self.init_tracker()

    def test_ids_increase_by_one_per_create(self):
        first = self.run_cli("create", "--title", "One", env=self.cli_env)
        second = self.run_cli("create", "--title", "Two", env=self.cli_env)

        self.assertEqual(first.stdout.strip(), "OIT-1")
        self.assertEqual(second.stdout.strip(), "OIT-2")

    def test_a_hand_created_higher_number_is_respected(self):
        hand = self.root / "issues" / "OIT-7.md"
        hand.write_text(
            "---\nid: OIT-7\ntitle: Hand written\nstate: open\n---\n\nBy hand.\n",
            encoding="utf-8",
        )

        result = self.run_cli("create", "--title", "Next", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout.strip(), "OIT-8")
        self.assertIn("By hand.", hand.read_text(encoding="utf-8"))

    def test_archived_ids_are_counted_so_numbers_are_never_recycled(self):
        created = self.run_cli("create", "--title", "Shipped", env=self.cli_env)
        self.assertEqual(created.returncode, 0, created)
        note = self.root / "issues" / "OIT-1.md"
        note.rename(self.root / "archive" / "OIT-1.md")

        result = self.run_cli("create", "--title", "After archive", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout.strip(), "OIT-2")

    def test_a_note_named_differently_still_counts_its_id(self):
        hand = self.root / "issues" / "notes.md"
        hand.write_text(
            "---\nid: OIT-1\ntitle: Hand written\nstate: open\n---\n\nBy hand.\n",
            encoding="utf-8",
        )

        result = self.run_cli("create", "--title", "Next", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(
            result.stdout.strip(),
            "OIT-2",
            "the id property, not the filename, is what allocates the next number",
        )
        self.assertIn("By hand.", hand.read_text(encoding="utf-8"))

    def test_the_highest_id_property_wins_across_both_folders(self):
        (self.root / "archive" / "notes.md").write_text(
            "---\nid: OIT-5\ntitle: Archived by hand\nstate: closed\n---\n\nBy hand.\n",
            encoding="utf-8",
        )
        (self.root / "issues" / "OIT-2.md").write_text(
            "---\nid: OIT-2\ntitle: Named by hand\nstate: open\n---\n\nBy hand.\n",
            encoding="utf-8",
        )

        result = self.run_cli("create", "--title", "Next", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout.strip(), "OIT-6")


class IndexNoteListsStayCurrent(VaultCase):
    def setUp(self):
        super().setUp()
        self.root = self.init_tracker()

    def test_create_adds_the_issue_to_the_open_list_in_order(self):
        self.run_cli("create", "--title", "First thing", env=self.cli_env)
        self.run_cli("create", "--title", "Second thing", env=self.cli_env)

        index = (self.root / "index.md").read_text(encoding="utf-8")

        self.assertIn("1. [[OIT-1]] \u2014 First thing", index)
        self.assertIn("2. [[OIT-2]] \u2014 Second thing", index)
        self.assertLess(index.index("OIT-1"), index.index("OIT-2"))

    def test_the_archived_list_is_kept_current_too(self):
        self.run_cli("create", "--title", "Shipped", env=self.cli_env)
        (self.root / "issues" / "OIT-1.md").rename(self.root / "archive" / "OIT-1.md")
        self.run_cli("create", "--title", "Live", env=self.cli_env)

        index = (self.root / "index.md").read_text(encoding="utf-8")

        open_section = index.split("## Open", 1)[1].split("## Archived", 1)[0]
        archived_section = index.split("## Archived", 1)[1]
        self.assertIn("[[OIT-2]]", open_section)
        self.assertNotIn("[[OIT-1]]", open_section)
        self.assertIn("1. [[OIT-1]] \u2014 Shipped", archived_section)

    def test_hand_edits_outside_the_lists_survive_a_create(self):
        index_path = self.root / "index.md"
        index_path.write_text(
            index_path.read_text(encoding="utf-8") + "\nA note from the human.\n",
            encoding="utf-8",
        )

        result = self.run_cli("create", "--title", "New", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertIn(
            "A note from the human.", index_path.read_text(encoding="utf-8")
        )


class ViewPrintsOneIssue(VaultCase):
    def setUp(self):
        super().setUp()
        self.root = self.init_tracker()
        created = self.run_cli(
            "create",
            "--title",
            "Pick up the work",
            "--body",
            "The body explains the work.",
            "--label",
            "ready-for-human",
            "--assignee",
            "david",
            env=self.cli_env,
        )
        self.assertEqual(created.returncode, 0, created)

    def test_view_prints_properties_body_and_comments(self):
        note = self.root / "issues" / "OIT-1.md"
        note.write_text(
            note.read_text(encoding="utf-8")
            + "\n### 2026-12-28 \u2014 david\n\nA decision recorded on the issue.\n",
            encoding="utf-8",
        )

        result = self.run_cli("view", "OIT-1", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertIn("OIT-1", result.stdout)
        self.assertIn("Pick up the work", result.stdout)
        self.assertIn("open", result.stdout)
        self.assertIn("ready-for-human", result.stdout)
        self.assertIn("david", result.stdout)
        self.assertIn("The body explains the work.", result.stdout)
        self.assertIn("A decision recorded on the issue.", result.stdout)
        self.assertIn("2026-12-28", result.stdout)

    def test_view_json_carries_properties_body_and_comments(self):
        note = self.root / "issues" / "OIT-1.md"
        note.write_text(
            note.read_text(encoding="utf-8")
            + "\n### 2026-12-28 \u2014 david\n\nA decision recorded on the issue.\n",
            encoding="utf-8",
        )

        result = self.run_cli("view", "OIT-1", "--json", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        issue = json_of(result)
        self.assertEqual(issue["id"], "OIT-1")
        self.assertEqual(issue["title"], "Pick up the work")
        self.assertEqual(issue["body"], "The body explains the work.")
        self.assertEqual(len(issue["comments"]), 1)
        self.assertEqual(issue["comments"][0]["date"], "2026-12-28")
        self.assertEqual(issue["comments"][0]["author"], "david")
        self.assertEqual(
            issue["comments"][0]["body"], "A decision recorded on the issue."
        )

    def test_view_accepts_a_lowercase_id(self):
        result = self.run_cli("view", "oit-1", "--json", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(json_of(result)["id"], "OIT-1")

    def test_an_unknown_id_exits_non_zero_with_a_clear_message(self):
        result = self.run_cli("view", "OIT-99", env=self.cli_env)

        self.assertNotEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout, "")
        self.assertIn("OIT-99", result.stderr)


class ListShowsWhatIsInFlight(VaultCase):
    def setUp(self):
        super().setUp()
        self.root = self.init_tracker()
        self.make("Open one", ["ready-for-agent"], assignee="david")
        self.make("Open two", ["needs-triage"], parent="OIT-1")
        self.make("Closed one", ["ready-for-agent"])
        self.close("OIT-3")

    def make(self, title, labels, parent=None, assignee=None):
        args = ["create", "--title", title]
        for label in labels:
            args += ["--label", label]
        if parent:
            args += ["--parent", parent]
        if assignee:
            args += ["--assignee", assignee]
        result = self.run_cli(*args, env=self.cli_env)
        self.assertEqual(result.returncode, 0, result)
        return result.stdout.strip()

    def close(self, issue_id):
        note = self.root / "issues" / ("%s.md" % issue_id)
        note.write_text(
            note.read_text(encoding="utf-8").replace("state: open", "state: closed"),
            encoding="utf-8",
        )

    def test_list_excludes_closed_issues_by_default(self):
        result = self.run_cli("list", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertIn("OIT-1", result.stdout)
        self.assertIn("OIT-2", result.stdout)
        self.assertNotIn("OIT-3", result.stdout)
        self.assertIn("Open one", result.stdout)

    def test_list_filters_by_label(self):
        result = self.run_cli("list", "--label", "needs-triage", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertIn("OIT-2", result.stdout)
        self.assertNotIn("OIT-1", result.stdout)

    def test_list_filters_by_parent(self):
        result = self.run_cli("list", "--parent", "OIT-1", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertIn("OIT-2", result.stdout)
        self.assertNotIn("OIT-1", result.stdout)

    def test_list_filters_by_assignee(self):
        result = self.run_cli("list", "--assignee", "david", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertIn("OIT-1", result.stdout)
        self.assertNotIn("OIT-2", result.stdout)

    def test_list_opts_into_closed_issues(self):
        result = self.run_cli("list", "--state", "closed", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertIn("OIT-3", result.stdout)
        self.assertNotIn("OIT-1", result.stdout)

    def test_list_opts_into_all_issues(self):
        result = self.run_cli("list", "--all", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        for issue_id in ("OIT-1", "OIT-2", "OIT-3"):
            self.assertIn(issue_id, result.stdout)

    def test_list_filters_by_state_open(self):
        result = self.run_cli("list", "--state", "open", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertIn("OIT-1", result.stdout)
        self.assertNotIn("OIT-3", result.stdout)

    def test_list_json_is_an_array_of_issues(self):
        result = self.run_cli("list", "--json", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        issues = json_of(result)
        self.assertIsInstance(issues, list)
        self.assertEqual([issue["id"] for issue in issues], ["OIT-1", "OIT-2"])
        self.assertEqual(issues[0]["title"], "Open one")
        self.assertEqual(issues[0]["labels"], ["ready-for-agent"])
        self.assertEqual(issues[0]["assignee"], "david")

    def test_list_json_honours_the_filters(self):
        result = self.run_cli("list", "--json", "--state", "closed", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual([issue["id"] for issue in json_of(result)], ["OIT-3"])

    def test_an_empty_list_is_success_with_no_rows(self):
        result = self.run_cli("list", "--label", "no-such-label", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout.strip(), "")

    def test_an_empty_json_list_is_an_empty_array(self):
        result = self.run_cli(
            "list", "--json", "--label", "no-such-label", env=self.cli_env
        )

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(json_of(result), [])


class ListRequiresAnIndexNote(VaultCase):
    """`list` reads the tracker, so it refuses a folder that is not one."""

    def setUp(self):
        super().setUp()
        self.write_config(trackers_dir="tracker")
        (self.vault / "tracker" / "repo").mkdir(parents=True)

    def assert_refused(self, result):
        self.assertEqual(result.returncode, 1, result)
        self.assertEqual(result.stdout, "")
        self.assertIn("index note", result.stderr)

    def test_list_refuses_a_folder_with_no_index_note(self):
        self.assert_refused(self.run_cli("list", env=self.cli_env))

    def test_list_json_refuses_a_folder_with_no_index_note(self):
        self.assert_refused(self.run_cli("list", "--json", env=self.cli_env))


class CreateStaysInsideTheTrackerRoot(VaultCase):
    def test_a_symlinked_issues_folder_pointing_out_is_refused(self):
        import os

        self.init_tracker()
        outside = self.base / "outside"
        outside.mkdir()
        root = self.vault / "tracker" / self.repo.name
        (root / "issues").rmdir()
        os.symlink(outside, root / "issues")
        before = self.snapshot(outside)

        result = self.run_cli("create", "--title", "Escaping", env=self.cli_env)

        self.assertNotEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout, "")
        self.assertIn("outside the tracker root", result.stderr)
        self.assertEqual(self.snapshot(outside), before, "nothing may be written outside")
