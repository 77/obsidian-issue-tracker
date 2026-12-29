#!/usr/bin/env python3
"""Prove the confinement sweep is real: bypass the chokepoint in a copy and watch it fail."""

import pathlib
import shutil
import subprocess
import sys
import tempfile

SRC = pathlib.Path(__file__).resolve().parents[2]
work = pathlib.Path(tempfile.mkdtemp(prefix="mut-proof-"))
dst = work / "repo"
shutil.copytree(SRC, dst, ignore=shutil.ignore_patterns(".git", ".scratch", "__pycache__"))

script = dst / "scripts" / "obsidian_issues.py"
text = script.read_text()
old = "        return resolve_within(self.tracker_root, relative)"
if old not in text:
    print("ANCHOR NOT FOUND — cannot mutate")
    sys.exit(2)
script.write_text(text.replace(old, "        return Path(self.tracker_root) / relative", 1))
print("mutated: Context.resolve bypasses resolve_within in %s" % dst)

suite = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                       cwd=str(dst), capture_output=True, text=True)
print("=== full suite, chokepoint bypassed ===")
print(suite.stderr.strip().splitlines()[-1])

sweep = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests",
                        "-p", "test_confinement.py", "-v"],
                       cwd=str(dst), capture_output=True, text=True)
print("=== confinement sweep alone, chokepoint bypassed ===")
for line in sweep.stderr.splitlines():
    if "EveryCommandRefusesAnEscapingPath" in line or line.startswith("FAILED") or line.startswith("Ran "):
        print(line.strip()[:150])

shutil.rmtree(work, ignore_errors=True)
print("cleaned up %s" % work)
