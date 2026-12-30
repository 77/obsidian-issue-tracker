"""Acceptance tests for `block`, `unblock`, and `frontier` (ticket 06)."""

import json

from support import VaultCase


class BlockingCase(VaultCase):
    """A tracker with a helper for creating issues and reading them back."""

    def setUp(self):
        super().setUp()
        self.root = self.init_tracker()

    def create(self, title, *extra):
        result = self.run_cli("create", "--title", title, *extra, env=self.cli_env)
        self.assertEqual(result.returncode, 0, result)
        return result.stdout.strip()

    def view(self, issue_id):
        result = self.run_cli("view", issue_id, "--json", env=self.cli_env)
        self.assertEqual(result.returncode, 0, result)
        return json.loads(result.stdout)

    def note_text(self, issue_id):
        return (self.root / "issues" / ("%s.md" % issue_id)).read_text(encoding="utf-8")


class BlockRecordsAnEdge(BlockingCase):
    def setUp(self):
        super().setUp()
        self.create("The blocker")
        self.create("The blocked")

    def test_block_writes_the_blockers_id_into_blocked_by(self):
        result = self.run_cli("block", "OIT-1", "OIT-2", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout.strip(), "OIT-2")
        self.assertEqual(self.view("OIT-2")["blocked_by"], ["OIT-1"])
        self.assertEqual(self.view("OIT-1")["blocked_by"], [])
        self.assertIn("blocked_by:", self.note_text("OIT-2"))

    def test_block_does_not_duplicate_an_edge_already_present(self):
        first = self.run_cli("block", "OIT-1", "OIT-2", env=self.cli_env)
        self.assertEqual(first.returncode, 0, first)

        second = self.run_cli("block", "OIT-1", "OIT-2", env=self.cli_env)

        self.assertEqual(second.returncode, 0, second)
        self.assertEqual(self.view("OIT-2")["blocked_by"], ["OIT-1"])

    def test_block_does_not_duplicate_an_edge_recorded_in_another_case(self):
        first = self.run_cli("block", "OIT-1", "OIT-2", env=self.cli_env)
        self.assertEqual(first.returncode, 0, first)

        second = self.run_cli("block", "oit-1", "OIT-2", env=self.cli_env)

        self.assertEqual(second.returncode, 0, second)
        self.assertEqual(self.view("OIT-2")["blocked_by"], ["OIT-1"])

    def test_block_keeps_existing_blockers_and_appends_the_new_one(self):
        third = self.create("A second blocker")

        self.run_cli("block", "OIT-1", "OIT-2", env=self.cli_env)
        result = self.run_cli("block", third, "OIT-2", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(self.view("OIT-2")["blocked_by"], ["OIT-1", "OIT-3"])

    def test_block_preserves_the_body_and_comments_of_the_blocked_issue(self):
        note = self.root / "issues" / "OIT-2.md"
        note.write_text(
            note.read_text(encoding="utf-8")
            + "\n### 2026-12-28 \u2014 david\n\nA decision recorded on the issue.\n",
            encoding="utf-8",
        )

        result = self.run_cli("block", "OIT-1", "OIT-2", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        issue = self.view("OIT-2")
        self.assertEqual(issue["blocked_by"], ["OIT-1"])
        self.assertEqual(issue["title"], "The blocked")
        self.assertEqual(len(issue["comments"]), 1)
        self.assertEqual(
            issue["comments"][0]["body"], "A decision recorded on the issue."
        )

    def test_block_refuses_an_unknown_blocker(self):
        result = self.run_cli("block", "OIT-99", "OIT-2", env=self.cli_env)

        self.assertNotEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout, "")
        self.assertIn("OIT-99", result.stderr)
        self.assertEqual(self.view("OIT-2")["blocked_by"], [])

    def test_block_refuses_an_unknown_blocked_issue(self):
        result = self.run_cli("block", "OIT-1", "OIT-99", env=self.cli_env)

        self.assertNotEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout, "")
        self.assertIn("OIT-99", result.stderr)

    def test_block_refuses_an_issue_blocking_itself(self):
        result = self.run_cli("block", "OIT-1", "OIT-1", env=self.cli_env)

        self.assertNotEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout, "")
        self.assertIn("itself", result.stderr)
        self.assertEqual(self.view("OIT-1")["blocked_by"], [])


class BlockAndUnblockPreserveTheNoteBody(BlockingCase):
    """A blocking edge is a frontmatter change; nothing below the fence may move."""

    PREAMBLE = (
        "\n## Comments\n"
        "\n"
        "A preamble the human wrote above the first comment.\n"
        "\n"
        "### 2026-12-28 \u2014 david\n"
        "\n"
        "A decision recorded on the issue.\n"
        "\n"
        "### A subheading inside the comment body\n"
        "\n"
        "More of the same comment.\n"
    )

    def setUp(self):
        super().setUp()
        self.create("The blocker")
        self.create("The blocked", "--body", "The body explains the work.")
        self.note = self.root / "issues" / "OIT-2.md"
        self.note.write_text(
            self.note.read_text(encoding="utf-8") + self.PREAMBLE, encoding="utf-8"
        )

    def body_after_the_fence(self):
        return self.note.read_text(encoding="utf-8").split("---\n", 2)[2]

    def test_block_leaves_the_body_and_the_comments_byte_for_byte(self):
        before = self.body_after_the_fence()

        result = self.run_cli("block", "OIT-1", "OIT-2", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(self.body_after_the_fence(), before)
        self.assertEqual(self.view("OIT-2")["blocked_by"], ["OIT-1"])

    def test_unblock_leaves_the_body_and_the_comments_byte_for_byte(self):
        blocked = self.run_cli("block", "OIT-1", "OIT-2", env=self.cli_env)
        self.assertEqual(blocked.returncode, 0, blocked)
        before = self.body_after_the_fence()

        result = self.run_cli("unblock", "OIT-1", "OIT-2", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(self.body_after_the_fence(), before)
        self.assertEqual(self.view("OIT-2")["blocked_by"], [])


class UnblockRemovesAnEdge(BlockingCase):
    def setUp(self):
        super().setUp()
        self.create("The blocker")
        self.create("The blocked")
        self.create("A second blocker")
        blocked = self.run_cli("block", "OIT-1", "OIT-2", env=self.cli_env)
        self.assertEqual(blocked.returncode, 0, blocked)

    def test_unblock_removes_the_edge(self):
        result = self.run_cli("unblock", "OIT-1", "OIT-2", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout.strip(), "OIT-2")
        self.assertEqual(self.view("OIT-2")["blocked_by"], [])

    def test_unblock_keeps_the_other_blockers(self):
        added = self.run_cli("block", "OIT-3", "OIT-2", env=self.cli_env)
        self.assertEqual(added.returncode, 0, added)

        result = self.run_cli("unblock", "OIT-1", "OIT-2", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(self.view("OIT-2")["blocked_by"], ["OIT-3"])

    def test_unblock_is_a_no_op_when_the_edge_is_absent(self):
        before = self.snapshot(self.root)

        result = self.run_cli("unblock", "OIT-3", "OIT-2", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout, "")
        self.assertEqual(self.snapshot(self.root), before, "a no-op must not write")

    def test_unblock_refuses_an_unknown_issue(self):
        result = self.run_cli("unblock", "OIT-1", "OIT-99", env=self.cli_env)

        self.assertNotEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout, "")
        self.assertIn("OIT-99", result.stderr)
        self.assertEqual(self.view("OIT-2")["blocked_by"], ["OIT-1"])


class FrontierAnswersWhatCanStartNow(BlockingCase):
    def setUp(self):
        super().setUp()
        self.map = self.create("The wayfinding effort", "--label", "wayfinder:map")
        self.assertEqual(self.map, "OIT-1")

    def child(self, title, *extra):
        return self.create(title, "--parent", self.map, *extra)

    def close(self, issue_id):
        note = self.root / "issues" / ("%s.md" % issue_id)
        note.write_text(
            note.read_text(encoding="utf-8").replace("state: open", "state: closed"),
            encoding="utf-8",
        )

    def frontier(self, *extra):
        result = self.run_cli("frontier", "--parent", self.map, *extra, env=self.cli_env)
        self.assertEqual(result.returncode, 0, result)
        return result

    def ids(self, result):
        return [line.split()[0] for line in result.stdout.splitlines() if line.strip()]

    def test_the_map_is_an_ordinary_issue_carrying_the_wayfinder_label(self):
        issue = self.view(self.map)

        self.assertEqual(issue["labels"], ["wayfinder:map"])
        self.assertEqual(issue["state"], "open")
        self.assertIsNone(issue["parent"])

    def test_children_link_to_the_map_by_the_parent_property(self):
        child = self.child("First child")

        self.assertEqual(self.view(child)["parent"], self.map)

    def test_frontier_returns_open_unblocked_unassigned_children(self):
        first = self.child("First child")
        second = self.child("Second child")

        result = self.frontier()

        self.assertEqual(self.ids(result), [first, second])
        self.assertIn("First child", result.stdout)

    def test_frontier_excludes_children_whose_blockers_are_still_open(self):
        blocker = self.child("The blocker")
        blocked = self.child("Held back", "--blocked-by", blocker)

        result = self.frontier()

        self.assertEqual(self.ids(result), [blocker])
        self.assertNotIn(blocked, self.ids(result))

    def test_frontier_excludes_children_that_are_already_assigned(self):
        free = self.child("Free work")
        taken = self.child("Claimed work", "--assignee", "david")

        result = self.frontier()

        self.assertEqual(self.ids(result), [free])
        self.assertNotIn(taken, self.ids(result))

    def test_frontier_includes_a_child_once_every_blocker_is_closed(self):
        first = self.child("First blocker")
        second = self.child("Second blocker")
        blocked = self.child(
            "Held back", "--blocked-by", first, "--blocked-by", second
        )

        self.close(first)
        after_one = self.frontier()
        self.assertNotIn(blocked, self.ids(after_one))

        self.close(second)
        after_both = self.frontier()
        self.assertIn(blocked, self.ids(after_both))

    def test_frontier_excludes_closed_children(self):
        done = self.child("Finished work")
        self.close(done)

        result = self.frontier()

        self.assertEqual(self.ids(result), [])

    def test_frontier_excludes_children_of_another_map(self):
        other_map = self.create("Another effort", "--label", "wayfinder:map")
        mine = self.child("Mine")
        theirs = self.create("Theirs", "--parent", other_map)

        result = self.frontier()

        self.assertEqual(self.ids(result), [mine])
        self.assertNotIn(theirs, self.ids(result))

    def test_frontier_excludes_a_child_whose_blocker_does_not_exist(self):
        dangling = self.child("Held by a ghost", "--blocked-by", "OIT-99")

        result = self.frontier()

        self.assertEqual(self.ids(result), [])
        self.assertNotIn(dangling, self.ids(result))

    def test_frontier_json_is_an_array_of_issues(self):
        first = self.child("First child")
        self.child("Held back", "--blocked-by", first)
        self.child("Claimed work", "--assignee", "david")

        result = self.frontier("--json")

        issues = json.loads(result.stdout)
        self.assertIsInstance(issues, list)
        self.assertEqual([issue["id"] for issue in issues], [first])
        self.assertEqual(issues[0]["title"], "First child")
        self.assertEqual(issues[0]["parent"], self.map)
        self.assertEqual(issues[0]["blocked_by"], [])
        self.assertIsNone(issues[0]["assignee"])

    def test_frontier_json_is_an_empty_array_when_nothing_can_start(self):
        result = self.frontier("--json")

        self.assertEqual(json.loads(result.stdout), [])

    def test_frontier_returns_empty_for_an_issue_with_no_children(self):
        plain = self.create("Just an issue")

        result = self.run_cli("frontier", "--parent", plain, env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout, "")

    def test_frontier_refuses_an_unknown_map(self):
        result = self.run_cli("frontier", "--parent", "OIT-99", env=self.cli_env)

        self.assertNotEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout, "")
        self.assertIn("OIT-99", result.stderr)

    def test_frontier_requires_a_map(self):
        result = self.run_cli("frontier", env=self.cli_env)

        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("--parent", result.stderr)


class FrontierAnswersForASpecToo(BlockingCase):
    def setUp(self):
        super().setUp()
        self.spec = self.create("The spec", "--label", "ready-for-agent")
        self.assertEqual(self.spec, "OIT-1")

    def child(self, title, *extra):
        return self.create(title, "--parent", self.spec, *extra)

    def frontier(self, *extra):
        result = self.run_cli(
            "frontier", "--parent", self.spec, *extra, env=self.cli_env
        )
        self.assertEqual(result.returncode, 0, result)
        return result

    def ids(self, result):
        return [line.split()[0] for line in result.stdout.splitlines() if line.strip()]

    def test_a_spec_without_the_wayfinder_label_answers_for_its_children(self):
        first = self.child("First ticket")
        second = self.child("Second ticket")

        self.assertEqual(self.ids(self.frontier()), [first, second])

    def test_a_spec_frontier_respects_blocked_by(self):
        first = self.child("First ticket")
        second = self.child("Second ticket", "--blocked-by", first)

        self.assertEqual(self.ids(self.frontier()), [first])

    def test_the_label_filter_narrows_the_frontier(self):
        self.child("Implementation ticket", "--label", "ready-for-agent")
        self.child("Triage ticket", "--label", "needs-triage")

        self.assertEqual(
            self.ids(self.frontier("--label", "ready-for-agent")), ["OIT-2"]
        )

    def test_the_json_shape_matches_the_map_frontier(self):
        self.child("First ticket")

        payload = json.loads(self.frontier("--json").stdout)

        self.assertEqual(len(payload), 1)
        self.assertEqual(
            sorted(payload[0]),
            [
                "assignee",
                "blocked_by",
                "closed",
                "created",
                "id",
                "labels",
                "location",
                "parent",
                "path",
                "state",
                "title",
                "updated",
            ],
        )
