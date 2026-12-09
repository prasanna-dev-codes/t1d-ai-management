"""Describe the exact PR #4 blob changes and locked dependencies using local Git objects."""

import argparse
import hashlib
import json
import subprocess
import tomllib
from pathlib import Path

BASE = "4a9a73a46b2a2828d4dc791494f5144754026094"
RESEARCH = "146b677fdbc2203ddff17b5574e93eaf06e50693"


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args]).decode().strip()


def category(path: str) -> str:
    p = Path(path)
    if "/artifacts/" in path:
        return "pinned synthetic artifact"
    if p.suffix in {".md", ".png"}:
        return "research documentation or figure"
    if p.name == "artifacts.json":
        return "local artifact inventory without weights"
    if "synthetic" in p.name and p.suffix in {".json", ".csv"}:
        return "synthetic fixture or benchmark aggregate"
    if p.suffix == ".json":
        return "aggregate research results or reference metadata"
    if "/tests/" in path or path.startswith("tests/") or p.name.startswith("test_"):
        return "research or compatibility tests"
    if path.startswith("scripts/") or "/research_qualification/" in path:
        return "offline evaluation tools"
    if path.startswith("phases/") and p.suffix == ".py":
        return "offline research module"
    return "engineering or CI"


def inventory() -> dict:
    entries = []
    for path in git("diff", "--name-only", BASE, RESEARCH).splitlines():
        blob = subprocess.check_output(["git", "show", RESEARCH + ":" + path])
        entries.append(
            {
                "path": path,
                "classification": category(path),
                "sha256": hashlib.sha256(blob).hexdigest(),
                "bytes": len(blob),
            }
        )
    commits = git("log", "--reverse", "--format=%H|%s", BASE + ".." + RESEARCH).splitlines()
    uv = tomllib.loads(Path("uv.lock").read_text(encoding="utf-8"))
    npm = json.loads(Path("package-lock.json").read_bytes())["packages"]
    return {
        "application_base": BASE,
        "research_head": RESEARCH,
        "tree": git("rev-parse", RESEARCH + "^{tree}"),
        "ordered_commits": [
            {"commit": c.split("|", 1)[0], "subject": c.split("|", 1)[1]} for c in commits
        ],
        "pr4_files": entries,
        "python_packages": [{"name": p["name"], "version": p["version"]} for p in uv["package"]],
        "npm_resolutions": [
            {"location": k, "version": v.get("version"), "integrity": v.get("integrity")}
            for k, v in sorted(npm.items())
            if k
        ],
        "dependency_lock_sha256": {
            p: hashlib.sha256(subprocess.check_output(["git", "show", "HEAD:" + p])).hexdigest()
            for p in ("uv.lock", "package-lock.json")
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.output.open("x", encoding="utf-8") as out:
        json.dump(inventory(), out, indent=2, ensure_ascii=False)
        out.write("\n")
