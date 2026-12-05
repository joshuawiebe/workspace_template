#!/usr/bin/env python3
"""Dev-only release helper: test on dev, publish a test-free tree to main.

`main` is the product users clone. `dev` also carries `tests/`, this script, the test
workflow, `AGENTS.md` and `.openhands/`. The release commit is built from the dev tree
with those dev-only paths removed, so tests and agent notes never reach `main`.

Usage:
    python3 tests/release.py --version 1.2.0
    python3 tests/release.py --version 1.2.0 --no-parent   # first release
    python3 tests/release.py --version 1.2.0 --pr          # open a PR instead
    python3 tests/release.py --version 1.2.0 --dry-run
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEV_ONLY = ("tests", ".github/workflows/test.yml", "AGENTS.md", ".openhands")
REPO = "https://github.com/joshuawiebe/workspace_template"


def run(args: list[str], env: dict | None = None, check: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run(
        args, cwd=str(ROOT), env=env, text=True, capture_output=True, check=False
    )
    if check and proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip().splitlines()
        raise SystemExit(f"command failed: {' '.join(args)}\n{detail[-1] if detail else ''}")
    return proc


def git(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return run(["git", *args], check=check)


def ensure_clean() -> None:
    branch = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    if branch != "dev":
        raise SystemExit(f"release from dev, not {branch}")
    if git("status", "--porcelain").stdout.strip():
        raise SystemExit("working tree is not clean; commit first")
    git("fetch", "--quiet", "origin", "+refs/heads/dev:refs/remotes/origin/dev", check=False)
    behind = git("rev-list", "--count", "HEAD..origin/dev").stdout.strip()
    if behind and behind != "0":
        raise SystemExit("dev is behind origin/dev; pull first")


def use_commit_identity() -> None:
    """Use the author of the current dev HEAD for the release commit and tag."""
    name = git("log", "-1", "--format=%an").stdout.strip()
    email = git("log", "-1", "--format=%ae").stdout.strip()
    if name:
        os.environ["GIT_AUTHOR_NAME"] = os.environ["GIT_COMMITTER_NAME"] = name
    if email:
        os.environ["GIT_AUTHOR_EMAIL"] = os.environ["GIT_COMMITTER_EMAIL"] = email


def run_tests() -> None:
    print(":: running the test suite")
    proc = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=str(ROOT)
    )
    if proc.returncode != 0:
        raise SystemExit("tests failed; nothing released")


def bump_version(version: str) -> None:
    path = ROOT / "bin" / "wsp"
    text = path.read_text()
    new_text, count = re.subn(
        r'^VERSION = "[^"]+"', f'VERSION = "{version}"', text, count=1, flags=re.M
    )
    if not count:
        raise SystemExit("could not find VERSION in bin/wsp")
    if new_text == text:
        print(f":: bin/wsp already reports {version}")
        return
    path.write_text(new_text)
    git("add", "bin/wsp")
    git("commit", "-m", f"chore: release v{version}")
    print(f":: bumped bin/wsp to {version}")


def product_tree() -> str:
    """Tree of the dev HEAD without tests or the dev-only workflow."""
    with tempfile.TemporaryDirectory(prefix="wsp-release-") as tmp:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(tmp) / "index")}
        run(["git", "read-tree", "HEAD"], env=env)
        for path in DEV_ONLY:
            run(["git", "rm", "--cached", "-r", "-q", "--ignore-unmatch", path], env=env)
        return run(["git", "write-tree"], env=env).stdout.strip()


def release_commit(tree: str, version: str, parent: str | None) -> str:
    args = ["commit-tree", tree]
    if parent:
        args += ["-p", parent]
    args += ["-m", f"Release v{version}"]
    return git(*args).stdout.strip()


def tag_release(version: str, commit: str) -> str:
    tag = f"v{version}"
    exists = git("rev-parse", "--verify", "--quiet", f"refs/tags/{tag}", check=False)
    if exists.returncode == 0:
        raise SystemExit(f"tag {tag} already exists")
    git("tag", "-a", tag, "-m", f"wsp {version}", commit)
    return tag


def push_release(commit: str, tag: str) -> None:
    git("fetch", "--quiet", "origin", "+refs/heads/main:refs/remotes/origin/main", check=False)
    git("update-ref", "refs/heads/main", commit)
    git("push", "--force-with-lease", "origin", f"{commit}:refs/heads/main")
    git("push", "origin", f"refs/tags/{tag}")
    git("push", "origin", "dev")


def notes(version: str, body: str | None) -> str:
    if body:
        return body
    return (
        f"wsp {version}\n\n"
        "One command for a git-submodule workspace.\n\n"
        "Install or upgrade:\n"
        "  ./install.sh\n"
        "  wsp upgrade\n\n"
        f"Full documentation: {REPO}#readme"
    )


def api_release(tag: str, version: str, body: str) -> bool:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        return False
    payload = json.dumps(
        {"tag_name": tag, "name": f"wsp {version}", "body": body, "draft": False, "prerelease": False}
    ).encode()
    request = urllib.request.Request(
        REPO.replace("https://github.com/", "https://api.github.com/repos/") + "/releases",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "wsp-release",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            data = json.load(response)
    except urllib.error.HTTPError as error:
        print(f":: API release failed: {error.code} {error.read().decode()[:200]}")
        return False
    print(f":: release {data['html_url']}")
    return True


def github_release(tag: str, version: str, body: str) -> None:
    if shutil.which("gh"):
        proc = run(
            [
                "gh",
                "release",
                "create",
                tag,
                "--verify-tag",
                "--title",
                f"wsp {version}",
                "--notes",
                body,
            ],
            check=False,
        )
        if proc.returncode == 0:
            return
        print(f":: gh release failed: {proc.stderr.strip()}")
    if api_release(tag, version, body):
        return
    print(f":: create it manually at {REPO}/releases/new?tag={tag}")


def main() -> int:
    parser = argparse.ArgumentParser(description="release the product tree to main")
    parser.add_argument("--version", required=True, help="version to release, e.g. 1.2.0")
    parser.add_argument("--notes", help="release notes (default: generated)")
    parser.add_argument("--no-parent", action="store_true", help="first release: main has no parent")
    parser.add_argument("--pr", action="store_true", help="push a release branch and open a PR")
    parser.add_argument("--no-push", action="store_true", help="build the commit locally only")
    parser.add_argument("--dry-run", action="store_true", help="print the plan, change nothing")
    args = parser.parse_args()

    ensure_clean()
    use_commit_identity()
    run_tests()

    if args.dry_run:
        print(f":: product tree {product_tree()[:8]} (tests excluded)")
        print(f":: would tag v{args.version} on main")
        return 0

    bump_version(args.version)
    if git("status", "--porcelain").stdout.strip():
        raise SystemExit("version bump left uncommitted changes")

    tree = product_tree()
    main_ref = git("rev-parse", "--verify", "--quiet", "refs/heads/main", check=False)
    parent = None if args.no_parent or main_ref.returncode != 0 else main_ref.stdout.strip()
    commit = release_commit(tree, args.version, parent)
    print(f":: release commit {commit[:8]} (parent {parent[:8] if parent else 'none'})")

    if args.no_push:
        print(":: not pushing (--no-push)")
        return 0

    if args.pr:
        branch = f"release/v{args.version}"
        git("push", "origin", f"{commit}:refs/heads/{branch}")
        proc = run(
            [
                "gh",
                "pr",
                "create",
                "--base",
                "main",
                "--head",
                branch,
                "--title",
                f"Release v{args.version}",
                "--body",
                notes(args.version, args.notes),
            ],
            check=False,
        )
        if proc.returncode != 0:
            raise SystemExit(f"could not open the PR: {proc.stderr.strip()}")
        print(proc.stdout.strip())
        print(f":: after merge: git tag -a v{args.version} -m 'wsp {args.version}' main && git push origin v{args.version}")
        return 0

    tag = tag_release(args.version, commit)
    push_release(commit, tag)
    github_release(tag, args.version, notes(args.version, args.notes))
    print(f":: released {tag}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())