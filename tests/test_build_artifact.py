"""Acceptance tests for the versioned skill ZIP and its CI contract."""

import hashlib
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
BUILDER = ROOT / "scripts" / "build_skill_zip.py"
WORKFLOW = ROOT / ".github" / "workflows" / "build-skill.yml"
GITVERSION = ROOT / "GitVersion.yml"
SKILL_NAME = "setup-obsidian-issue-tracker"


class BuildArtifact(unittest.TestCase):
    def test_build_creates_versioned_reproducible_skill_zip_and_check_extracts_entrypoint(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary)
            version = "1.2.3-alpha.4+ci.7"
            command = [sys.executable, str(BUILDER), "build", version, "--output-dir", str(output)]
            built = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)

            archive = output / (SKILL_NAME + "-" + version + ".zip")
            self.assertTrue(archive.is_file(), built.stdout)
            with zipfile.ZipFile(archive) as zipped:
                names = set(zipped.namelist())
                prefix = SKILL_NAME + "/"
                self.assertTrue(names)
                self.assertTrue(all(name.startswith(prefix) for name in names))
                self.assertIn(prefix + "SKILL.md", names)
                self.assertIn(prefix + "scripts/obsidian_issues.py", names)
                self.assertIn(prefix + "templates/issue-tracker-other.md", names)
                self.assertEqual(zipped.read(prefix + "VERSION").decode().strip(), version)

            checked = subprocess.run(
                [sys.executable, str(BUILDER), "check", str(archive)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(checked.returncode, 0, checked.stderr)

            first_hash = hashlib.sha256(archive.read_bytes()).hexdigest()
            rebuilt = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(rebuilt.returncode, 0, rebuilt.stderr)
            second_hash = hashlib.sha256(archive.read_bytes()).hexdigest()
            self.assertEqual(first_hash, second_hash)

    def test_gitversion_v7_and_workflow_cover_history_versions_and_artifacts_without_release_publishing(self):
        self.assertTrue(GITVERSION.is_file())
        config = GITVERSION.read_text(encoding="utf-8")
        self.assertIn("workflow: GitHubFlow/v1", config)
        self.assertIn("tag-prefix: '[vV]?'", config)
        self.assertRegex(config, r"label:\s*alpha")
        self.assertIn("unknown:", config)
        self.assertNotIn("next-version", config)

        self.assertTrue(WORKFLOW.is_file())
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("push:", workflow)
        self.assertIn("pull_request:", workflow)
        self.assertIn("fetch-depth: 0", workflow)
        self.assertIn("gittools/actions/gitversion/setup@v5", workflow)
        self.assertIn("versionSpec: '7.0.x'", workflow)
        self.assertIn("gittools/actions/gitversion/execute@v5", workflow)
        self.assertIn("${{ steps.gitversion.outputs.fullSemVer }}", workflow)
        self.assertIn("actions/upload-artifact@", workflow)
        self.assertNotIn("release:", workflow)
        self.assertNotIn("softprops/action-gh-release", workflow)
        self.assertNotIn("gh release upload", workflow)

    def test_build_archive_contains_no_repository_or_generated_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            result = subprocess.run(
                [sys.executable, str(BUILDER), "build", "0.0.0-alpha.1", "--output-dir", temporary],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            archive = Path(temporary) / (SKILL_NAME + "-0.0.0-alpha.1.zip")
            with zipfile.ZipFile(archive) as zipped:
                names = set(zipped.namelist())
            self.assertFalse(any(".git" in name.split("/") for name in names))
            self.assertFalse(any("__pycache__" in name for name in names))
            self.assertFalse(any(name.startswith("skills/") for name in names))


if __name__ == "__main__":
    unittest.main()
