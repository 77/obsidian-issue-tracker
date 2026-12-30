"""Acceptance checks for the installable Obsidian setup skill."""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "setup-obsidian-issue-tracker"
ENTRY = SKILL / "SKILL.md"
CLI = SKILL / "scripts" / "obsidian_issues.py"
TEMPLATE = SKILL / "templates" / "issue-tracker-obsidian.md"


class SkillPackage(unittest.TestCase):
    def test_skill_has_discoverable_skills_sh_metadata_and_layout(self):
        self.assertTrue(ENTRY.is_file(), "skill root must contain SKILL.md")
        text = ENTRY.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\n"))
        frontmatter = text.split("---\n", 2)[1]
        name = re.search(r"^name:\s*([a-z0-9-]+)\s*$", frontmatter, re.M)
        description = re.search(r"^description:\s*(.+)$", frontmatter, re.M)
        self.assertIsNotNone(name, "skills.sh requires a lowercase hyphenated name")
        self.assertEqual(name.group(1), SKILL.name)
        self.assertIsNotNone(description, "skills.sh requires a description")
        self.assertTrue(description.group(1).strip('"').strip())
        self.assertRegex(frontmatter, r"(?m)^disable-model-invocation:\s*true\s*$")
        self.assertNotIn("Use when", description.group(1))
        copies = [
            path.relative_to(ROOT).as_posix()
            for path in ROOT.rglob("obsidian_issues.py")
            if ".git" not in path.parts
        ]
        self.assertEqual(copies, ["skills/setup-obsidian-issue-tracker/scripts/obsidian_issues.py"])
        self.assertTrue(CLI.is_file(), "the Python CLI must be bundled under scripts/")
        self.assertTrue(TEMPLATE.is_file(), "the Other tracker template must be bundled")
        self.assertIn("setup-matt-pocock-skills", text)
        self.assertIn("Read the complete", text)
        self.assertIn("follow it as written", text)
        self.assertIn("**Other**", text)
        self.assertIn("templates/issue-tracker-obsidian.md", text)
        self.assertIn("standalone setup flow", text)
        self.assertIn("user-approved", text)
        self.assertIn("stop", text.lower())
        self.assertIn("draft", text.lower())
        self.assertIn("approval", text.lower())
        self.assertIn("scripts/obsidian_issues.py", text)

    def test_other_tracker_template_follows_the_matt_tracker_skeleton(self):
        self.assertTrue(TEMPLATE.is_file())
        text = TEMPLATE.read_text(encoding="utf-8")
        headings = re.findall(r"(?m)^## (.+)$", text)
        for required in (
            "Conventions",
            'When a skill says "publish to the issue tracker"',
            'When a skill says "fetch the relevant ticket"',
            "Wayfinding operations",
        ):
            with self.subTest(heading=required):
                self.assertIn(required, headings)
        self.assertTrue(text.startswith("# Issue tracker: Obsidian\n"))
        for detail in (
            "OBSIDIAN_ISSUES_VAULT",
            ".obsidian-issues.local.json",
            "trackers_dir",
            "repo_slug",
            "Python 3",
            "Windows",
        ):
            with self.subTest(detail=detail):
                self.assertIn(detail, text)
        self.assertIn("scripts/obsidian_issues.py", text)
        self.assertIn("<vault>/<trackers-dir>/<repo-slug>", text)
        self.assertIn("info --json", text)

    def test_triage_labels_live_in_their_own_doc_not_the_tracker_template(self):
        template = TEMPLATE.read_text(encoding="utf-8")
        labels_doc = ROOT / "docs" / "agents" / "triage-labels.md"
        tracker_doc = ROOT / "docs" / "agents" / "issue-tracker.md"
        for role in (
            "needs-triage",
            "needs-info",
            "ready-for-agent",
            "ready-for-human",
            "wontfix",
        ):
            with self.subTest(role=role):
                self.assertNotIn(role, template)
                self.assertNotIn(role, tracker_doc.read_text(encoding="utf-8"))
                self.assertIn(role, labels_doc.read_text(encoding="utf-8"))
        self.assertNotIn("Triage-label mapping", template)
        self.assertIn("triage-labels.md", template)
        self.assertNotIn("GLOSSARY.md", template)
        self.assertNotIn("docs/adr/", template)

    def test_bundled_cli_runs_with_python_stdlib_and_reinitializes_safely(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            repo = base / "repo-with-a-space"
            vault = base / "vault with spaces"
            repo.mkdir()
            vault.mkdir()
            common = [sys.executable, "-S", str(CLI), "--repo-root", str(repo)]

            help_result = subprocess.run(
                common + ["init", "--help"], capture_output=True, text=True
            )
            self.assertEqual(help_result.returncode, 0, help_result.stderr)

            init = subprocess.run(
                common
                + [
                    "init",
                    "--vault",
                    str(vault),
                    "--trackers-dir",
                    "teams/trackers",
                    "--prefix",
                    "OIT",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(init.returncode, 0, init.stderr)
            root = vault / "teams" / "trackers" / repo.name
            self.assertEqual(init.stdout.strip(), "teams/trackers/" + repo.name)
            self.assertTrue((root / "index.md").is_file())
            self.assertTrue((root / "issues").is_dir())
            self.assertTrue((root / "archive").is_dir())
            self.assertTrue((root / "out-of-scope").is_dir())
            self.assertTrue((root / "board.base").is_file())
            self.assertTrue((root / "issues.base").is_file())

            index = root / "index.md"
            board = root / "board.base"
            index.write_text(
                index.read_text(encoding="utf-8") + "\nuser edit\n",
                encoding="utf-8",
            )
            board.write_text("user-edited board\n", encoding="utf-8")
            rerun = subprocess.run(
                common
                + [
                    "init",
                    "--vault",
                    str(vault),
                    "--trackers-dir",
                    "teams/trackers",
                    "--prefix",
                    "OIT",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(rerun.returncode, 0, rerun.stderr)
            self.assertTrue(index.read_text(encoding="utf-8").endswith("user edit\n"))
            self.assertEqual(board.read_text(encoding="utf-8"), "user-edited board\n")
            config = json.loads((repo / ".obsidian-issues.json").read_text(encoding="utf-8"))
            self.assertEqual(
                config,
                {"trackers_dir": "teams/trackers", "repo_slug": repo.name},
            )
            self.assertEqual(
                (repo / ".gitignore").read_text(encoding="utf-8").splitlines().count(
                    ".obsidian-issues.local.json"
                ),
                1,
            )

            environment = os.environ.copy()
            environment["OBSIDIAN_ISSUES_VAULT"] = str(vault)
            verify = subprocess.run(
                common + ["info", "--json"],
                env=environment,
                capture_output=True,
                text=True,
            )
            self.assertEqual(verify.returncode, 0, verify.stderr)
            verified = json.loads(verify.stdout)
            self.assertEqual(verified["tracker_root"], "teams/trackers/" + repo.name)
            self.assertEqual(verified["prefix"], "OIT")

            (repo / ".obsidian-issues.local.json").write_text(
                json.dumps({"vault": str(vault)}), encoding="utf-8"
            )
            local_verify = subprocess.run(
                common + ["info", "--json"], capture_output=True, text=True
            )
            self.assertEqual(local_verify.returncode, 0, local_verify.stderr)
            self.assertEqual(
                json.loads(local_verify.stdout)["tracker_root"],
                "teams/trackers/" + repo.name,
            )


if __name__ == "__main__":
    unittest.main()
