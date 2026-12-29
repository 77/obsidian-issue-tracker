"""Acceptance tests for `edit` and `comment` (ticket 03)."""

import json

from support import VaultCase

COMMENTS_HEADING = "## Comments"
EM_DASH = "\u2014"


class EditCase(VaultCase):
    """A tracker holding a parent map, a blocker, and one issue to edit."""

    def setUp(self):
        super().setUp()
        self.root = self.init_tracker()
        self.make("Parent map")
        self.make("Blocker")
        self.make(
            "The work",
            body="Original body.",
            labels=["needs-triage"],
            assignee="david",
        )

    def make(self, title, body=None, labels=(), assignee=None):
        args = ["create", "--title", title]
        if body is not None:
            args += ["--body", body]
        for label in labels:
            args += ["--label", label]
        if assignee:
            args += ["--assignee", assignee]
        result = self.run_cli(*args, env=self.cli_env)
        self.assertEqual(result.returncode, 0, result)
        return result.stdout.strip()

    def note(self, issue_id):
        return self.root / "issues" / ("%s.md" % issue_id)

    def set_property(self, issue_id, key, value):
        """Rewrite one frontmatter line by hand, as a human editing the vault would."""
        path = self.note(issue_id)
        lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
        rewritten = [
            "%s: %s\n" % (key, value) if line.startswith("%s:" % key) else line
            for line in lines
        ]
        path.write_text("".join(rewritten), encoding="utf-8")

    def view(self, issue_id):
        result = self.run_cli("view", issue_id, "--json", env=self.cli_env)
        self.assertEqual(result.returncode, 0, result)
        return json.loads(result.stdout)


class EditChangesIssueProperties(EditCase):
    def test_edit_changes_title_body_labels_assignee_parent_and_blockers(self):
        result = self.run_cli(
            "edit",
            "OIT-3",
            "--title",
            "The work, revised",
            "--body",
            "Revised body.",
            "--label",
            "ready-for-agent",
            "--label",
            "wayfinder:map",
            "--assignee",
            "sam",
            "--parent",
            "OIT-1",
            "--blocked-by",
            "OIT-2",
            env=self.cli_env,
        )

        self.assertEqual(result.returncode, 0, result)
        issue = self.view("OIT-3")
        self.assertEqual(issue["title"], "The work, revised")
        self.assertEqual(issue["body"], "Revised body.")
        self.assertEqual(issue["labels"], ["ready-for-agent", "wayfinder:map"])
        self.assertEqual(issue["assignee"], "sam")
        self.assertEqual(issue["parent"], "OIT-1")
        self.assertEqual(issue["blocked_by"], ["OIT-2"])

    def test_edit_replaces_the_label_list_rather_than_appending_to_it(self):
        result = self.run_cli(
            "edit", "OIT-3", "--label", "ready-for-human", env=self.cli_env
        )

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(self.view("OIT-3")["labels"], ["ready-for-human"])

    def test_edit_leaves_properties_it_was_not_given_alone(self):
        result = self.run_cli(
            "edit", "OIT-3", "--title", "Only the title", env=self.cli_env
        )

        self.assertEqual(result.returncode, 0, result)
        issue = self.view("OIT-3")
        self.assertEqual(issue["title"], "Only the title")
        self.assertEqual(issue["body"], "Original body.")
        self.assertEqual(issue["labels"], ["needs-triage"])
        self.assertEqual(issue["assignee"], "david")
        self.assertEqual(issue["state"], "open")

    def test_edit_clears_an_assignee_given_as_an_empty_value(self):
        result = self.run_cli("edit", "OIT-3", "--assignee", "", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertIsNone(self.view("OIT-3")["assignee"])

    def test_edit_updates_the_updated_property_and_leaves_created_alone(self):
        self.set_property("OIT-3", "created", "2020-01-01")
        self.set_property("OIT-3", "updated", "2020-01-01")

        result = self.run_cli(
            "edit", "OIT-3", "--title", "Touched", env=self.cli_env
        )

        self.assertEqual(result.returncode, 0, result)
        issue = self.view("OIT-3")
        self.assertEqual(issue["created"], "2020-01-01")
        self.assertRegex(issue["updated"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertNotEqual(
            issue["updated"], "2020-01-01", "edit must bump the updated property"
        )

    def test_edit_keeps_the_index_note_list_title_current(self):
        result = self.run_cli(
            "edit", "OIT-3", "--title", "Renamed work", env=self.cli_env
        )

        self.assertEqual(result.returncode, 0, result)
        index = (self.root / "index.md").read_text(encoding="utf-8")
        self.assertIn("[[OIT-3]] %s Renamed work" % EM_DASH, index)
        self.assertNotIn("The work", index)

    def test_edit_preserves_comments_already_on_the_issue(self):
        commented = self.run_cli(
            "comment",
            "OIT-3",
            "--body",
            "A decision already recorded.",
            "--author",
            "david",
            "--date",
            "2026-12-28",
            env=self.cli_env,
        )
        self.assertEqual(commented.returncode, 0, commented)

        result = self.run_cli(
            "edit", "OIT-3", "--body", "New body.", env=self.cli_env
        )

        self.assertEqual(result.returncode, 0, result)
        issue = self.view("OIT-3")
        self.assertEqual(issue["body"], "New body.")
        self.assertEqual(len(issue["comments"]), 1)
        self.assertEqual(issue["comments"][0]["body"], "A decision already recorded.")

    def test_edit_refuses_an_unknown_id_and_writes_nothing(self):
        before = self.snapshot(self.root)

        result = self.run_cli(
            "edit", "OIT-99", "--title", "Nowhere", env=self.cli_env
        )

        self.assertNotEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout, "")
        self.assertIn("OIT-99", result.stderr)
        self.assertEqual(self.snapshot(self.root), before, "nothing may be written")

    def test_edit_with_no_changes_is_refused_and_writes_nothing(self):
        before = self.snapshot(self.root)

        result = self.run_cli("edit", "OIT-3", env=self.cli_env)

        self.assertNotEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout, "")
        self.assertTrue(result.stderr.strip(), "a refusal must explain itself")
        self.assertEqual(self.snapshot(self.root), before, "nothing may be written")

    def test_edit_refuses_an_empty_title_and_writes_nothing(self):
        before = self.snapshot(self.root)

        result = self.run_cli("edit", "OIT-3", "--title", "   ", env=self.cli_env)

        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("title", result.stderr)
        self.assertEqual(self.snapshot(self.root), before, "nothing may be written")


class CommentAppendsDatedBlocks(VaultCase):
    def setUp(self):
        super().setUp()
        self.root = self.init_tracker()
        created = self.run_cli(
            "create",
            "--title",
            "The work",
            "--body",
            "Original body.",
            env=self.cli_env,
        )
        self.assertEqual(created.returncode, 0, created)

    def note(self):
        return self.root / "issues" / "OIT-1.md"

    def text(self):
        return self.note().read_text(encoding="utf-8")

    def comment(self, body, author="david", date="2026-12-28"):
        return self.run_cli(
            "comment",
            "OIT-1",
            "--body",
            body,
            "--author",
            author,
            "--date",
            date,
            env=self.cli_env,
        )

    def test_comment_appends_a_dated_attributed_block_under_the_heading(self):
        result = self.comment("Decided to split the work.")

        self.assertEqual(result.returncode, 0, result)
        text = self.text()
        self.assertIn(COMMENTS_HEADING, text)
        self.assertIn("### 2026-12-28 %s david" % EM_DASH, text)
        self.assertIn("Decided to split the work.", text)
        self.assertEqual(text.count(COMMENTS_HEADING), 1)
        self.assertLess(text.index(COMMENTS_HEADING), text.index("### 2026-12-28"))

    def test_the_heading_is_created_on_the_first_comment_when_absent(self):
        self.note().write_text(
            "---\nid: OIT-1\ntitle: Hand written\nstate: open\n---\n\nBy hand.\n",
            encoding="utf-8",
        )

        result = self.comment("First note on a hand-written issue.")

        self.assertEqual(result.returncode, 0, result)
        text = self.text()
        self.assertEqual(text.count(COMMENTS_HEADING), 1)
        self.assertIn("By hand.", text)
        self.assertIn("### 2026-12-28 %s david" % EM_DASH, text)
        self.assertIn("First note on a hand-written issue.", text)
        self.assertLess(text.index("By hand."), text.index(COMMENTS_HEADING))

    def test_two_comments_append_in_order_under_one_heading(self):
        first = self.comment("First decision.", date="2026-12-28")
        second = self.comment("Second decision.", author="sam", date="2026-12-29")

        self.assertEqual(first.returncode, 0, first)
        self.assertEqual(second.returncode, 0, second)
        text = self.text()
        self.assertEqual(text.count(COMMENTS_HEADING), 1)
        first_heading = "### 2026-12-28 %s david" % EM_DASH
        second_heading = "### 2026-12-29 %s sam" % EM_DASH
        self.assertIn(first_heading, text)
        self.assertIn(second_heading, text)
        self.assertLess(text.index(first_heading), text.index(second_heading))
        self.assertLess(text.index("First decision."), text.index("Second decision."))
        viewed = self.run_cli("view", "OIT-1", "--json", env=self.cli_env)
        self.assertEqual(viewed.returncode, 0, viewed)
        self.assertEqual(
            [
                (comment["date"], comment["author"], comment["body"])
                for comment in json.loads(viewed.stdout)["comments"]
            ],
            [
                ("2026-12-28", "david", "First decision."),
                ("2026-12-29", "sam", "Second decision."),
            ],
        )

    def test_comment_leaves_the_frontmatter_untouched(self):
        before = self.text().split("---", 2)[1]

        result = self.comment("A note that changes no property.")

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(self.text().split("---", 2)[1], before)

    def test_view_reads_the_comment_back(self):
        self.comment("A decision recorded on the issue.")

        result = self.run_cli("view", "OIT-1", "--json", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        issue = json.loads(result.stdout)
        self.assertEqual(len(issue["comments"]), 1)
        self.assertEqual(issue["comments"][0]["date"], "2026-12-28")
        self.assertEqual(issue["comments"][0]["author"], "david")
        self.assertEqual(
            issue["comments"][0]["body"], "A decision recorded on the issue."
        )
        self.assertEqual(issue["body"], "Original body.")

    def test_commenting_on_an_unknown_id_exits_non_zero_with_nothing_written(self):
        before = self.snapshot(self.root)

        result = self.run_cli(
            "comment", "OIT-99", "--body", "Nowhere", "--author", "david",
            env=self.cli_env,
        )

        self.assertNotEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout, "")
        self.assertIn("OIT-99", result.stderr)
        self.assertEqual(self.snapshot(self.root), before, "nothing may be written")

    def test_comment_refuses_an_empty_body_and_writes_nothing(self):
        before = self.snapshot(self.root)

        result = self.run_cli(
            "comment", "OIT-1", "--body", "   ", "--author", "david",
            env=self.cli_env,
        )

        self.assertNotEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout, "")
        self.assertEqual(self.snapshot(self.root), before, "nothing may be written")
