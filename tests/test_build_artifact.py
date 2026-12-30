"""Acceptance tests for the versioned skill ZIP and its CI contract."""

import hashlib
import json
import os
import re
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
                self.assertIn(prefix + "templates/issue-tracker-obsidian.md", names)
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

    def test_gitversion_v7_and_workflow_build_and_attach_versioned_release_assets(self):
        self.assertTrue(GITVERSION.is_file())
        config = GITVERSION.read_text(encoding="utf-8")
        self.assertIn("workflow: GitHubFlow/v1", config)
        self.assertIn("tag-prefix: '[vV]?'", config)
        self.assertRegex(config, r"(?s)main:\s*\n\s*label: ''")
        self.assertRegex(config, r"(?s)unknown:\s*\n\s*label: alpha")
        self.assertNotIn("next-version", config)

        self.assertTrue(WORKFLOW.is_file())
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("push:", workflow)
        self.assertIn("branches:", workflow)
        self.assertIn("pull_request:", workflow)
        self.assertRegex(workflow, r"(?m)^  release:\n    types:\n      - published$")
        self.assertRegex(workflow, r"(?m)^    tags:\n      - 'v\*'\n      - 'V\*'\n      - '\[0-9\]\*'$")
        self.assertIn("fetch-depth: 0", workflow)
        self.assertIn("gittools/actions/gitversion/setup@v5", workflow)
        self.assertIn("versionSpec: '7.0.x'", workflow)
        self.assertIn("gittools/actions/gitversion/execute@v5", workflow)
        self.assertIn("${{ steps.gitversion.outputs.fullSemVer }}", workflow)
        self.assertIn("actions/upload-artifact@", workflow)
        workflow_permissions = workflow.split("jobs:", 1)[0]
        self.assertIn("permissions:\n  contents: read", workflow_permissions)
        self.assertIn("contents: write", workflow)
        self.assertIn(
            "full-sem-ver: ${{ steps.gitversion.outputs.fullSemVer }}", workflow
        )
        self.assertIn("needs.build-skill.outputs.full-sem-ver", workflow)
        self.assertIn("github.event.release.tag_name", workflow)
        self.assertIn("github.ref_name", workflow)
        self.assertIn("scripts/publish_release_asset.sh", workflow)
        self.assertIn(
            "group: skill-release-${{ github.event.release.tag_name || github.ref_name }}",
            workflow,
        )
        self.assertIn("cancel-in-progress: false", workflow)
        self.assertIn(
            "if: github.event_name == 'release' || startsWith(github.ref, 'refs/tags/')",
            workflow,
        )
        self.assertIn(
            "RELEASE_TAG: ${{ github.event_name == 'release' && github.event.release.tag_name || github.ref_name }}",
            workflow,
        )
        built_asset = (
            "dist/setup-obsidian-issue-tracker-${{ steps.gitversion.outputs.fullSemVer }}.zip"
        )
        attached_asset = (
            "dist/setup-obsidian-issue-tracker-${{ needs.build-skill.outputs.full-sem-ver }}.zip"
        )
        self.assertIn("path: " + built_asset, workflow)
        self.assertIn("ASSET_PATH: " + attached_asset, workflow)
        self.assertIn(
            "name: setup-obsidian-issue-tracker-${{ needs.build-skill.outputs.full-sem-ver }}.zip",
            workflow,
        )
        build_job = workflow.split("  build-skill:\n", 1)[1].split(
            "\n  attach-release-asset:", 1
        )[0]
        release_job = workflow.split("  attach-release-asset:\n", 1)[1]
        self.assertNotIn("contents: write", build_job)
        self.assertNotIn("concurrency:", build_job)
        self.assertIn(
            "group: skill-release-${{ github.event.release.tag_name || github.ref_name }}",
            release_job,
        )
        self.assertIn("permissions:\n      contents: write", release_job)

    def test_workflow_tag_and_published_release_events_attach_one_named_asset(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        tag_expression = re.search(r"(?m)^\s+RELEASE_TAG: \$\{\{ (.+) \}\}$", workflow)
        asset_expression = re.search(r"(?m)^\s+ASSET_PATH: (.+)$", workflow)
        self.assertIsNotNone(tag_expression)
        self.assertEqual(
            tag_expression.group(1),
            "github.event_name == 'release' && github.event.release.tag_name || github.ref_name",
        )
        self.assertIsNotNone(asset_expression)
        self.assertEqual(
            asset_expression.group(1),
            "dist/setup-obsidian-issue-tracker-${{ needs.build-skill.outputs.full-sem-ver }}.zip",
        )

        version = "1.2.3"
        asset_name = "setup-obsidian-issue-tracker-" + version + ".zip"
        with tempfile.TemporaryDirectory() as temporary:
            temp = Path(temporary)
            fake_bin = temp / "bin"
            fake_bin.mkdir()
            state = temp / "release-assets.json"
            gh = fake_bin / "gh"
            gh.write_text(
                "#!/usr/bin/env python3\n"
                "import json, os, sys\n"
                "state = os.environ['FAKE_RELEASE_ASSETS']\n"
                "if sys.argv[1:3] == ['release', 'view']:\n"
                "    print('false')\n"
                "elif sys.argv[1:3] == ['release', 'upload']:\n"
                "    assets = json.load(open(state, encoding='utf-8')) if os.path.exists(state) else {}\n"
                "    assets[sys.argv[3] + ':' + os.path.basename(sys.argv[4])] = sys.argv[4]\n"
                "    json.dump(assets, open(state, 'w', encoding='utf-8'))\n"
                "else:\n"
                "    raise SystemExit('unexpected gh arguments: ' + repr(sys.argv[1:]))\n",
                encoding="utf-8",
            )
            gh.chmod(0o755)
            dist = temp / "dist"
            dist.mkdir()
            asset = dist / asset_name
            asset.write_bytes(b"versioned skill archive")
            env = os.environ.copy()
            env.update(
                {
                    "PATH": str(fake_bin) + os.pathsep + env["PATH"],
                    "FAKE_RELEASE_ASSETS": str(state),
                }
            )
            uploader = ROOT / "scripts" / "publish_release_asset.sh"

            payloads = (
                {"event_name": "push", "ref_name": "v1.2.3"},
                {
                    "event_name": "release",
                    "ref_name": "v1.2.3",
                    "release": {"tag_name": "v1.2.3"},
                },
            )
            resolved = []
            for payload in payloads:
                release_tag = (
                    payload["release"]["tag_name"]
                    if payload["event_name"] == "release"
                    else payload["ref_name"]
                )
                resolved_asset = asset_expression.group(1).replace(
                    "${{ needs.build-skill.outputs.full-sem-ver }}", version
                )
                self.assertEqual(Path(resolved_asset).name, asset_name)
                resolved.append((release_tag, Path(resolved_asset).name))
                for _ in range(2):
                    result = subprocess.run(
                        ["bash", str(uploader), release_tag, str(asset)],
                        env=env,
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)

            self.assertEqual(resolved, [("v1.2.3", asset_name)] * 2)
            self.assertEqual(
                json.loads(state.read_text(encoding="utf-8")),
                {"v1.2.3:" + asset_name: str(asset)},
            )

    def test_release_asset_uploader_skips_missing_and_draft_releases_and_clobbers_published_asset(self):
        uploader = ROOT / "scripts" / "publish_release_asset.sh"
        self.assertTrue(uploader.is_file())
        with tempfile.TemporaryDirectory() as temporary:
            temp = Path(temporary)
            fake_bin = temp / "bin"
            fake_bin.mkdir()
            gh = fake_bin / "gh"
            gh.write_text(
                "#!/usr/bin/env python3\n"
                "import json, os, sys\n"
                "with open(os.environ['GH_CALL_LOG'], 'a', encoding='utf-8') as log:\n"
                "    log.write(json.dumps(sys.argv[1:]) + '\\n')\n"
                "if sys.argv[1:3] == ['release', 'view']:\n"
                "    if os.environ.get('FAKE_RELEASE_MISSING') == '1':\n"
                "        print('release not found', file=sys.stderr)\n"
                "        raise SystemExit(1)\n"
                "    if os.environ.get('FAKE_RELEASE_ERROR') == '1':\n"
                "        print('API unavailable', file=sys.stderr)\n"
                "        raise SystemExit(1)\n"
                "    print('true' if os.environ.get('FAKE_RELEASE_DRAFT') == '1' else 'false')\n"
                "elif sys.argv[1:3] == ['release', 'upload']:\n"
                "    raise SystemExit(0)\n"
                "else:\n"
                "    raise SystemExit('unexpected gh arguments: ' + repr(sys.argv[1:]))\n",
                encoding="utf-8",
            )
            gh.chmod(0o755)
            asset = temp / "setup-obsidian-issue-tracker-1.2.3.zip"
            asset.write_bytes(b"zip")
            log = temp / "calls.jsonl"
            base_env = os.environ.copy()
            base_env.update(
                {
                    "PATH": str(fake_bin) + os.pathsep + base_env["PATH"],
                    "GH_CALL_LOG": str(log),
                    "GITHUB_REPOSITORY": "example/project",
                }
            )

            for scenario, overrides, expected_returncode, expected_uploads in (
                ("missing", {"FAKE_RELEASE_MISSING": "1"}, 0, 0),
                ("draft", {"FAKE_RELEASE_DRAFT": "1"}, 0, 0),
                ("lookup-error", {"FAKE_RELEASE_ERROR": "1"}, 1, 0),
                ("published", {}, 0, 1),
            ):
                with self.subTest(scenario=scenario):
                    log.write_text("", encoding="utf-8")
                    env = base_env | overrides
                    result = subprocess.run(
                        ["bash", str(uploader), "v1.2.3", str(asset)],
                        env=env,
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(result.returncode, expected_returncode, result.stderr)
                    calls = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
                    views = [call for call in calls if call[:2] == ["release", "view"]]
                    self.assertEqual(
                        views,
                        [["release", "view", "v1.2.3", "--json", "isDraft", "--jq", ".isDraft"]],
                    )
                    uploads = [call for call in calls if call[:2] == ["release", "upload"]]
                    self.assertEqual(len(uploads), expected_uploads, result.stdout)
                    if expected_uploads:
                        self.assertEqual(
                            uploads[0],
                            ["release", "upload", "v1.2.3", str(asset), "--clobber"],
                        )

            log.write_text("", encoding="utf-8")
            for _ in range(2):
                result = subprocess.run(
                    ["bash", str(uploader), "v1.2.3", str(asset)],
                    env=base_env,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
            repeated_uploads = [
                json.loads(line)
                for line in log.read_text(encoding="utf-8").splitlines()
                if json.loads(line)[:2] == ["release", "upload"]
            ]
            self.assertEqual(len(repeated_uploads), 2)
            self.assertTrue(all(call[-1] == "--clobber" for call in repeated_uploads))
            self.assertEqual(
                {(call[2], Path(call[3]).name) for call in repeated_uploads},
                {("v1.2.3", "setup-obsidian-issue-tracker-1.2.3.zip")},
            )
            self.assertNotIn("gh release create", uploader.read_text(encoding="utf-8"))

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
