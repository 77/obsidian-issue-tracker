"""Build and verify the versioned, extractable Obsidian setup skill archive."""

import argparse
import re
import stat
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath


ROOT = Path(__file__).resolve().parent.parent
SKILL_NAME = "setup-obsidian-issue-tracker"
SKILL_DIR = ROOT / "skills" / SKILL_NAME
REQUIRED_FILES = (
    "SKILL.md",
    "scripts/obsidian_issues.py",
    "templates/issue-tracker-obsidian.md",
)
VERSION_PATTERN = re.compile(
    r"^[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$"
)
FIXED_ZIP_TIME = (1980, 1, 1, 0, 0, 0)


def _files_to_package():
    files = []
    for path in sorted(SKILL_DIR.rglob("*")):
        if path.is_symlink():
            raise ValueError("skill package must not contain symlinks: %s" % path)
        if path.is_file() and "__pycache__" not in path.parts:
            files.append((path, PurePosixPath(SKILL_NAME, path.relative_to(SKILL_DIR).as_posix())))
    return files


def build(version, output_dir):
    """Write a deterministic versioned ZIP and return its path."""
    if not VERSION_PATTERN.fullmatch(version):
        raise ValueError("version must be a SemVer value from GitVersion")
    for relative in REQUIRED_FILES:
        if not (SKILL_DIR / relative).is_file():
            raise ValueError("required skill file is missing: %s" % relative)

    output_dir.mkdir(parents=True, exist_ok=True)
    archive_path = output_dir / (SKILL_NAME + "-" + version + ".zip")
    files = _files_to_package()
    version_bytes = (version + "\n").encode("ascii")
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for source, archive_name in files:
            _write_entry(archive, archive_name.as_posix(), source.read_bytes())
        _write_entry(archive, SKILL_NAME + "/VERSION", version_bytes)
    return archive_path


def _write_entry(archive, name, content):
    info = zipfile.ZipInfo(name, date_time=FIXED_ZIP_TIME)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.create_system = 3
    info.external_attr = (stat.S_IFREG | 0o644) << 16
    archive.writestr(info, content, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def check(archive_path):
    """Inspect, extract into a temporary skills directory, and run the CLI entrypoint."""
    archive_path = archive_path.resolve()
    prefix = SKILL_NAME + "/"
    with zipfile.ZipFile(archive_path) as archive:
        names = archive.namelist()
        if not names:
            raise ValueError("archive is empty")
        for name in names:
            parsed = PurePosixPath(name)
            if name.startswith("/") or ".." in parsed.parts or not name.startswith(prefix):
                raise ValueError("unexpected or unsafe archive path: %s" % name)
            info = archive.getinfo(name)
            if stat.S_ISLNK(info.external_attr >> 16):
                raise ValueError("archive must not contain symlinks: %s" % name)
        for relative in REQUIRED_FILES:
            if prefix + relative not in names:
                raise ValueError("archive is missing required skill file: %s" % relative)
        version = archive.read(prefix + "VERSION").decode("ascii").strip()
        if not VERSION_PATTERN.fullmatch(version):
            raise ValueError("archive VERSION is not a GitVersion SemVer value")
        if archive_path.name != SKILL_NAME + "-" + version + ".zip":
            raise ValueError("archive filename does not match its embedded VERSION")

        with tempfile.TemporaryDirectory(prefix="skill-zip-check-") as temporary:
            skills_dir = Path(temporary)
            archive.extractall(skills_dir)
            extracted_skill = skills_dir / SKILL_NAME
            for relative in REQUIRED_FILES:
                if not (extracted_skill / relative).is_file():
                    raise ValueError("extracted skill is missing: %s" % relative)
            result = subprocess.run(
                [sys.executable, "-S", str(extracted_skill / "scripts" / "obsidian_issues.py"), "--help"],
                capture_output=True,
                text=True,
            )
            if result.returncode != 0 or "init" not in result.stdout:
                raise ValueError("extracted bundled CLI entrypoint failed: %s" % result.stderr)
    return version


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    build_parser = commands.add_parser("build", help="build a versioned skill ZIP")
    build_parser.add_argument("version")
    build_parser.add_argument("--output-dir", type=Path, default=ROOT / "dist")
    check_parser = commands.add_parser("check", help="inspect and extract-check a skill ZIP")
    check_parser.add_argument("archive", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "build":
            print(build(args.version, args.output_dir))
        else:
            print("verified skill ZIP version " + check(args.archive))
    except (OSError, ValueError, zipfile.BadZipFile) as error:
        parser.error(str(error))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
