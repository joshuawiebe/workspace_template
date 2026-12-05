"""Tests for bin/wsp. Real git repositories, no mocks, no network."""

from __future__ import annotations

import json
import os
import pty
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

CLI = Path(__file__).resolve().parents[1] / "bin" / "wsp"
ROOT = CLI.parents[1]
CURRENT = re.search(r'VERSION = "([^"]+)"', CLI.read_text()).group(1)

README = """# Workspace

```filetree
workspace/
└─ README.md               # this file
```

Trailing prose stays put.
"""


class Sandbox:
    def __init__(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="wsp-test-"))
        self.addCleanup = None
        home = self.tmp / "home"
        home.mkdir()
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir()
        os.symlink(CLI, bin_dir / "wsp")
        self.env = {
            **os.environ,
            "HOME": str(home),
            "PATH": f"{bin_dir}:{os.environ.get('PATH', '')}",
            "XDG_CONFIG_HOME": str(home / ".config"),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "Test",
            "GIT_AUTHOR_EMAIL": "test@example.com",
            "GIT_COMMITTER_NAME": "Test",
            "GIT_COMMITTER_EMAIL": "test@example.com",
            "GIT_TERMINAL_PROMPT": "0",
            "NO_COLOR": "1",
            # Local-path submodules are blocked by default; allow them for the tests only.
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "protocol.file.allow",
            "GIT_CONFIG_VALUE_0": "always",
        }
        for key in (
            "GIT_DIR",
            "GIT_WORK_TREE",
            "GIT_INDEX_FILE",
            "GH_TOKEN",
            "GITHUB_TOKEN",
            "WSP_GITHUB_API",
            "WSP_UPSTREAM",
            "WSP_PROGRAM",
            "WSP_ROOT",
        ):
            self.env.pop(key, None)

    def cleanup(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def git(self, *args: str, cwd: Path) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["git", *args], cwd=str(cwd), env=self.env, check=True, capture_output=True, text=True
        )

    def run(self, *args: str, cwd: Path) -> subprocess.CompletedProcess:
        return self.run_path(CLI, *args, cwd=cwd)

    def run_path(self, cli: Path, *args: str, cwd: Path) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(cli), "--root", str(cwd), *args],
            cwd=str(cwd),
            env=self.env,
            check=False,
            capture_output=True,
            text=True,
        )

    def repo(self, name: str) -> Path:
        path = self.tmp / name
        path.mkdir()
        self.git("init", "-b", "main", cwd=path)
        self.git("config", "user.name", "Test", cwd=path)
        self.git("config", "user.email", "test@example.com", cwd=path)
        (path / "README.md").write_text(f"# {name}\n")
        self.git("add", "-A", cwd=path)
        self.git("commit", "-m", "init", cwd=path)
        return path

    def workspace(self) -> Path:
        path = self.tmp / "workspace"
        path.mkdir()
        self.git("init", "-b", "main", cwd=path)
        self.git("config", "user.name", "Test", cwd=path)
        self.git("config", "user.email", "test@example.com", cwd=path)
        # Local-path submodules need this; a real checkout uses ssh/https.
        self.git("config", "protocol.file.allow", "always", cwd=path)
        (path / "bin").mkdir()
        shutil.copy2(CLI, path / "bin" / "wsp")
        shutil.copy2(ROOT / "install.sh", path / "install.sh")
        (path / "completions").mkdir()
        shutil.copy2(ROOT / "completions" / "wsp.bash", path / "completions" / "wsp.bash")
        (path / ".gitmodules").write_text("")
        (path / "README.md").write_text(README)
        (path / ".gitignore").write_text("__pycache__/\n")
        self.git("add", "-A", cwd=path)
        self.git("commit", "-m", "init", cwd=path)
        return path

    def add(self, workspace: Path, name: str = "proj") -> Path:
        project = self.repo(name)
        result = self.run("add", str(project), name, "--commit", cwd=workspace)
        assert result.returncode == 0, result.stderr + result.stdout
        return project


class WspTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.box = Sandbox()
        self.addCleanup(self.box.cleanup)
        self.ws = self.box.workspace()

    def wsp(self, *args: str) -> subprocess.CompletedProcess:
        return self.box.run(*args, cwd=self.ws)

    def gitmodules(self) -> str:
        return (self.ws / ".gitmodules").read_text()


class BasicsTests(WspTestCase):
    def test_version_and_help(self):
        version = self.wsp("--version")
        self.assertEqual(version.returncode, 0)
        self.assertIn("wsp", version.stdout)
        self.assertEqual(self.wsp("--help").returncode, 0)

    def test_status_without_submodules_is_not_an_error(self):
        result = self.wsp("status")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("no submodules", result.stdout)

    def test_list_json_is_empty(self):
        result = self.wsp("list", "--json")
        self.assertEqual(json.loads(result.stdout), [])

    def test_list_rejects_two_output_formats(self):
        result = self.wsp("list", "--urls", "--paths")
        self.assertEqual(result.returncode, 2)
        self.assertIn("not allowed", result.stderr)

    def test_renamed_program_finds_the_root_without_gitmodules(self):
        (self.ws / ".gitmodules").unlink()
        env = {**self.box.env, "WSP_PROGRAM": "wsp-renamed"}
        result = subprocess.run(
            [sys.executable, str(self.ws / "bin" / "wsp"), "status"],
            cwd=str(self.ws),
            env=env,
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("no submodules", result.stdout)


class TuiTests(WspTestCase):
    def test_tui_falls_back_to_the_table_without_a_terminal(self):
        self.box.add(self.ws)
        result = self.wsp("tui")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("NAME", result.stdout)

    def test_help_lists_the_tui(self):
        result = self.wsp("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("tui", result.stdout)


class AddTests(WspTestCase):
    def test_add_registers_submodule_and_rewrites_readme(self):
        self.box.add(self.ws)
        content = self.gitmodules()
        self.assertIn('[submodule "proj"]', content)
        self.assertIn("ignore = all", content)
        self.assertIn("branch = main", content)
        self.assertTrue((self.ws / "proj" / "README.md").is_file())
        self.assertIn("proj/", (self.ws / "README.md").read_text())
        self.assertEqual(self.wsp("tree", "--check").returncode, 0)
        log = self.box.git("log", "-1", "--format=%s", cwd=self.ws).stdout.strip()
        self.assertEqual(log, "chore: add proj submodule")

    def test_add_rejects_a_duplicate(self):
        project = self.box.repo("proj")
        self.assertEqual(self.wsp("add", str(project), "proj").returncode, 0)
        duplicate = self.wsp("add", str(project), "proj")
        self.assertEqual(duplicate.returncode, 1)
        self.assertIn("already", duplicate.stderr)

    def test_add_supports_nested_submodule_paths(self):
        project = self.box.repo("kernel")
        result = self.wsp("add", str(project), "linux/linux_kernel", "--commit")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn('[submodule "linux/linux_kernel"]', self.gitmodules())
        self.assertTrue((self.ws / "linux" / "linux_kernel" / "README.md").is_file())
        record = json.loads(self.wsp("status", "--json").stdout)["submodules"][0]
        self.assertEqual(record["path"], "linux/linux_kernel")
        self.assertEqual(self.wsp("status", "linux_kernel").returncode, 0)
        self.assertEqual(self.wsp("list", "--paths").stdout.strip(), str(self.ws / "linux" / "linux_kernel"))
        text = (self.ws / "README.md").read_text()
        self.assertIn("├─ linux/", text)
        self.assertIn("│  └─ linux_kernel/", text)
        self.assertEqual(self.wsp("tree", "--check").returncode, 0)
        removed = self.wsp("remove", "linux_kernel", "--force", "--commit")
        self.assertEqual(removed.returncode, 0, removed.stderr + removed.stdout)
        self.assertFalse((self.ws / "linux" / "linux_kernel").exists())
        self.assertFalse((self.ws / "linux").exists())
        self.assertEqual(self.gitmodules(), "")

    def test_add_accepts_a_trailing_slash_on_a_nested_path(self):
        project = self.box.repo("api")
        result = self.wsp("add", str(project), "services/api/")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn('[submodule "services/api"]', self.gitmodules())
        self.assertTrue((self.ws / "services" / "api" / "README.md").is_file())

    def test_tree_renders_deep_nested_paths(self):
        project = self.box.repo("linux_kernel")
        result = self.wsp("add", str(project), "linux/kernel/linux_kernel", "--commit")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        text = (self.ws / "README.md").read_text()
        self.assertIn("├─ linux/", text)
        self.assertIn("│  └─ kernel/", text)
        self.assertIn("│     └─ linux_kernel/", text)
        self.assertEqual(self.wsp("tree", "--check").returncode, 0)

    def test_add_rejects_unsafe_paths(self):
        project = self.box.repo("proj")
        for path in ("../escape", "/absolute", "a//b", "a/./b"):
            result = self.wsp("add", str(project), path)
            self.assertEqual(result.returncode, 1, path)
            self.assertRegex(result.stderr.lower(), r"invalid|relative|must not")
        self.assertFalse((self.box.tmp / "escape").exists())

    def test_add_dry_run_changes_nothing(self):
        project = self.box.repo("proj")
        result = self.wsp("--dry-run", "add", str(project), "proj")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.ws / "proj").exists())
        self.assertEqual(self.gitmodules(), "")
        self.assertNotIn("proj/", (self.ws / "README.md").read_text())

    def test_status_json_reports_clean_submodule(self):
        self.box.add(self.ws)
        payload = json.loads(self.wsp("status", "--json").stdout)
        self.assertEqual(payload["count"], 1)
        record = payload["submodules"][0]
        self.assertEqual(record["state"], "clean")
        self.assertEqual(record["branch"], "main")
        self.assertFalse(record["drift"])
        self.assertEqual(record["behind"], 0)

    def test_status_detects_dirty_and_uninitialised(self):
        self.box.add(self.ws)
        (self.ws / "proj" / "scratch.txt").write_text("x")
        payload = json.loads(self.wsp("status", "--json").stdout)
        self.assertEqual(payload["submodules"][0]["state"], "dirty")

        self.box.git("submodule", "deinit", "-f", "proj", cwd=self.ws)
        payload = json.loads(self.wsp("status", "--json").stdout)
        self.assertIn(payload["submodules"][0]["state"], ("missing", "uninitialized"))


class UpdateTests(WspTestCase):
    def test_update_fast_forwards_and_commits_the_pointer(self):
        project = self.box.add(self.ws)
        (project / "new.txt").write_text("upstream\n")
        self.box.git("add", "-A", cwd=project)
        self.box.git("commit", "-m", "upstream change", cwd=project)

        result = self.wsp("update", "--no-pull", "--no-push")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("fast-forwarded", result.stdout)

        head = self.box.git("rev-parse", "HEAD", cwd=self.ws / "proj").stdout.strip()
        upstream = self.box.git("rev-parse", "HEAD", cwd=project).stdout.strip()
        self.assertEqual(head, upstream)
        message = self.box.git("log", "-1", "--format=%s", cwd=self.ws).stdout.strip()
        self.assertIn("bump proj", message)
        self.assertEqual(self.wsp("status", "--json").returncode, 0)

    def test_update_stashes_and_restores_local_changes(self):
        project = self.box.add(self.ws)
        (self.ws / "proj" / "local.txt").write_text("mine\n")
        (project / "upstream.txt").write_text("theirs\n")
        self.box.git("add", "-A", cwd=project)
        self.box.git("commit", "-m", "upstream", cwd=project)

        result = self.wsp("update", "--no-pull", "--no-push")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertTrue((self.ws / "proj" / "local.txt").is_file())
        self.assertIn("local.txt", self.box.git("status", "--porcelain", cwd=self.ws / "proj").stdout)

    def test_update_skips_a_feature_branch(self):
        self.box.add(self.ws)
        self.box.git("checkout", "-b", "feature", cwd=self.ws / "proj")
        result = self.wsp("update", "--no-pull", "--no-push")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("on 'feature'", result.stdout)

    def test_update_dry_run_leaves_the_pointer_alone(self):
        project = self.box.add(self.ws)
        before = self.box.git("rev-parse", "HEAD", cwd=self.ws / "proj").stdout.strip()
        (project / "new.txt").write_text("x")
        self.box.git("add", "-A", cwd=project)
        self.box.git("commit", "-m", "upstream", cwd=project)

        result = self.wsp("--dry-run", "update", "--no-pull", "--no-push")
        self.assertEqual(result.returncode, 0, result.stderr)
        after = self.box.git("rev-parse", "HEAD", cwd=self.ws / "proj").stdout.strip()
        self.assertEqual(before, after)

    def test_normalize_only_sorts_and_fills_defaults(self):
        (self.ws / ".gitmodules").write_text(
            '[submodule "zeta"]\n\tpath = zeta\n\turl = git@github.com:u/zeta.git\n'
            '[submodule "alpha"]\n\tpath = alpha\n\turl = git@github.com:u/alpha.git\n'
        )
        result = self.wsp("update", "--normalize-only", "--no-push")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        content = self.gitmodules()
        self.assertLess(content.index('[submodule "alpha"]'), content.index('[submodule "zeta"]'))
        self.assertEqual(content.count("ignore = all"), 2)
        self.assertEqual(content.count("branch = main"), 2)


class ShortcutTests(WspTestCase):
    def test_folder_shorthand_shows_a_status_card(self):
        self.box.add(self.ws)
        result = self.wsp("proj")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("branch", result.stdout)
        self.assertIn("main", result.stdout)
        self.assertIn("clean", result.stdout)
        self.assertIn(str(self.ws / "proj"), result.stdout)

    def test_folder_shorthand_runs_git_in_that_folder(self):
        self.box.add(self.ws)
        result = self.wsp("proj", "log", "--oneline", "-1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("init", result.stdout)

    def test_folder_shorthand_accepts_a_unique_prefix(self):
        self.box.add(self.ws)
        result = self.wsp("pro")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("proj", result.stdout)

    def test_folder_shorthand_reports_ambiguity(self):
        self.box.add(self.ws, "alpha")
        self.box.add(self.ws, "alpine")
        result = self.wsp("al")
        self.assertEqual(result.returncode, 1)
        self.assertIn("ambiguous", result.stderr)

    def test_cd_prints_the_path(self):
        self.box.add(self.ws)
        result = self.wsp("cd", "proj")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(Path(result.stdout.strip()), self.ws / "proj")

    def test_shell_init_defines_wsp_and_is_valid_bash(self):
        result = self.wsp("shell-init")
        self.assertEqual(result.returncode, 0)
        self.assertIn("wsp()", result.stdout)
        self.assertIn("_wsp_jump", result.stdout)
        self.assertNotIn("ws()", result.stdout)
        syntax = subprocess.run(
            ["bash", "-n"], input=result.stdout, text=True, capture_output=True, check=False
        )
        self.assertEqual(syntax.returncode, 0, syntax.stderr)

    def test_shell_init_makes_wsp_jump_and_pass_through(self):
        self.box.add(self.ws)
        script = f'eval "$(wsp shell-init)"; cd "{self.ws}"; wsp proj; pwd'
        result = subprocess.run(
            ["bash", "-c", script], env=self.box.env, capture_output=True, text=True
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(Path(result.stdout.strip()), self.ws / "proj")

        for command in ("status", "status proj", "proj log --oneline -1"):
            passthrough = subprocess.run(
                ["bash", "-c", f'eval "$(wsp shell-init)"; cd "{self.ws}"; wsp {command}'],
                env=self.box.env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(passthrough.returncode, 0, passthrough.stderr)
            self.assertTrue(passthrough.stdout.strip())

    def test_status_with_one_name_shows_a_card(self):
        self.box.add(self.ws)
        result = self.wsp("status", "proj")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("branch", result.stdout)
        self.assertIn("url", result.stdout)
        self.assertIn(str(self.ws / "proj"), result.stdout)

    def test_status_can_be_scoped_to_one_submodule(self):
        self.box.add(self.ws, "alpha")
        self.box.add(self.ws, "beta")
        payload = json.loads(self.wsp("status", "beta", "--json").stdout)
        self.assertEqual(payload["count"], 1)
        self.assertEqual(payload["submodules"][0]["name"], "beta")


class TreeTests(WspTestCase):
    def test_tree_check_detects_drift(self):
        self.assertEqual(self.wsp("tree").returncode, 0)
        self.assertEqual(self.wsp("tree", "--check").returncode, 0)
        with (self.ws / ".gitmodules").open("a") as handle:
            handle.write('[submodule "late"]\n\tpath = late\n\turl = git@example.com:u/late.git\n')
        result = self.wsp("tree", "--check")
        self.assertEqual(result.returncode, 1)
        self.assertIn("stale", result.stderr)

    def test_tree_groups_nested_paths(self):
        (self.ws / ".gitmodules").write_text(
            '[submodule "saved/foo"]\n\tpath = saved/foo\n\turl = git@github.com:u/foo.git\n'
        )
        self.assertEqual(self.wsp("tree").returncode, 0)
        text = (self.ws / "README.md").read_text()
        self.assertIn("├─ saved/", text)
        self.assertIn("│  └─ foo/", text)

    def test_normalize_preserves_unknown_keys(self):
        (self.ws / ".gitmodules").write_text(
            '[submodule "proj"]\n\tpath = proj\n\turl = git@github.com:u/proj.git\n\tupdate = !echo hi\n'
        )
        result = self.wsp("update", "--normalize-only", "--no-push")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("update = !echo hi", self.gitmodules())

    def test_tree_preserves_surrounding_text(self):
        self.wsp("tree")
        text = (self.ws / "README.md").read_text()
        self.assertTrue(text.startswith("# Workspace"))
        self.assertIn("Trailing prose stays put.", text)


CUSTOMIZE_README = """# Workspace <!-- TEMPLATE_START -->Template<!-- TEMPLATE_END -->

<!-- TEMPLATE_START -->
template text that should disappear
<!-- TEMPLATE_END -->

<!-- CLONE_URL_START -->
```bash
git clone --recursive <your-workspace-url>
```
<!-- CLONE_URL_END -->

ssh-keygen -t ed25519 -C "your-email@example.com"

cd <your-workspace-folder>

git@github.com:username/repo.git
https://github.com/username/repo.git

```filetree
workspace/
└─ README.md               # this file
```
"""


class CustomizeTests(WspTestCase):
    def prepare(self, origin: str) -> None:
        (self.ws / "README.md").write_text(CUSTOMIZE_README)
        self.box.git("remote", "add", "origin", origin, cwd=self.ws)

    def test_customize_fills_placeholders_in_a_real_repo(self):
        self.prepare("git@github.com:me/myrepo.git")
        result = self.wsp("init", "--customize")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        text = (self.ws / "README.md").read_text()
        self.assertIn("git clone --recursive git@github.com:me/myrepo.git", text)
        self.assertIn('ssh-keygen -t ed25519 -C "test@example.com"', text)
        self.assertIn("git@github.com:me/myrepo.git", text)
        self.assertIn("cd myrepo", text)
        self.assertNotIn("<your-workspace-url>", text)
        self.assertNotIn("<your-workspace-folder>", text)
        self.assertNotIn("template text", text)
        self.assertNotIn("username/repo", text)

    def test_customize_leaves_the_template_repo_alone(self):
        self.prepare("git@github.com:me/wsp-template.git")
        result = self.wsp("init", "--customize")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        text = (self.ws / "README.md").read_text()
        self.assertIn("template text", text)
        self.assertIn("<your-workspace-url>", text)


class UpgradeTests(WspTestCase):
    def make_repo(self, name: str) -> Path:
        path = self.box.tmp / name
        path.mkdir()
        self.box.git("init", "-b", "main", cwd=path)
        self.box.git("config", "user.name", "Test", cwd=path)
        self.box.git("config", "user.email", "test@example.com", cwd=path)
        return path

    def upstream(self, version: str = "9.9.9", marker: str = "new upstream", tag: str | None = None) -> Path:
        path = self.make_repo("upstream")
        (path / "bin").mkdir()
        (path / "bin" / "wsp").write_text(
            re.sub(r'VERSION = "[^"]+"', f'VERSION = "{version}"', CLI.read_text(), count=1)
        )
        (path / "install.sh").write_text(f"#!/usr/bin/env bash\n# {marker}\n")
        (path / "completions").mkdir()
        (path / "completions" / "wsp.bash").write_text(f"# {marker}\n")
        self.box.git("add", "-A", cwd=path)
        self.box.git("commit", "-m", marker, cwd=path)
        if tag:
            self.box.git("tag", "-a", tag, "-m", tag, cwd=path)
        return path

    def upstream_copy(self) -> Path:
        path = self.make_repo("upstream-copy")
        (path / "bin").mkdir()
        shutil.copy2(self.ws / "bin" / "wsp", path / "bin" / "wsp")
        shutil.copy2(self.ws / "install.sh", path / "install.sh")
        (path / "completions").mkdir()
        shutil.copy2(self.ws / "completions" / "wsp.bash", path / "completions" / "wsp.bash")
        self.box.git("add", "-A", cwd=path)
        self.box.git("commit", "-m", "v1", cwd=path)
        self.box.git("tag", "-a", f"v{CURRENT}", "-m", f"v{CURRENT}", cwd=path)
        (path / "install.sh").write_text("#!/usr/bin/env bash\n# newer\n")
        (path / "bin" / "wsp").write_text(
            re.sub(
                r'VERSION = "[^"]+"',
                'VERSION = "9.9.9"',
                (path / "bin" / "wsp").read_text(),
                count=1,
            )
        )
        self.box.git("add", "-A", cwd=path)
        self.box.git("commit", "-m", "v1.1", cwd=path)
        return path

    def seed(self) -> None:
        result = self.wsp("init")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertTrue((self.ws / ".wsp-upstream.json").is_file())

    def test_check_reports_an_available_update(self):
        upstream = self.upstream()
        self.seed()
        result = self.wsp("upgrade", "--check", "--source", str(upstream))
        self.assertEqual(result.returncode, 1)
        self.assertIn("9.9.9", result.stdout)

    def test_check_json_is_machine_readable(self):
        upstream = self.upstream()
        self.seed()
        result = self.wsp("upgrade", "--check", "--json", "--source", str(upstream))
        self.assertEqual(result.returncode, 1, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(
            payload, {"current": CURRENT, "latest": "9.9.9", "update": True}
        )

    def test_check_is_zero_when_current(self):
        upstream = self.upstream(version=CURRENT)
        self.seed()
        result = self.wsp("upgrade", "--check", "--source", str(upstream))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("up to date", result.stdout)

    def test_older_upstream_is_ignored(self):
        upstream = self.upstream(version="0.9.0")
        self.seed()
        before = (self.ws / "bin" / "wsp").read_text()
        result = self.wsp("upgrade", "--source", str(upstream))
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("already up to date", result.stdout)
        self.assertEqual(before, (self.ws / "bin" / "wsp").read_text())

    def test_upgrade_replaces_unmodified_managed_files(self):
        upstream = self.upstream()
        self.seed()
        result = self.wsp("upgrade", "--source", str(upstream))
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn('VERSION = "9.9.9"', (self.ws / "bin" / "wsp").read_text())
        self.assertIn("new upstream", (self.ws / "install.sh").read_text())
        manifest = json.loads((self.ws / ".wsp-upstream.json").read_text())
        self.assertEqual(manifest["version"], "9.9.9")

    def test_upgrade_keeps_local_edits_and_writes_wsp_new(self):
        upstream = self.upstream()
        self.seed()
        (self.ws / "install.sh").write_text("#!/usr/bin/env bash\n# my local change\n")
        result = self.wsp("upgrade", "--source", str(upstream))
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("my local change", (self.ws / "install.sh").read_text())
        self.assertTrue((self.ws / "install.sh.wsp-new").is_file())
        self.assertIn("kept local", result.stderr)

    def test_upgrade_force_overwrites_with_a_backup(self):
        upstream = self.upstream()
        self.seed()
        (self.ws / "install.sh").write_text("#!/usr/bin/env bash\n# my local change\n")
        result = self.wsp("upgrade", "--source", str(upstream), "--force")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("new upstream", (self.ws / "install.sh").read_text())
        backups = list((self.ws / ".wsp-backup").rglob("install.sh"))
        self.assertEqual(len(backups), 1)
        self.assertIn("my local change", backups[0].read_text())

    def test_upgrade_dry_run_changes_nothing(self):
        upstream = self.upstream()
        self.seed()
        before = (self.ws / "bin" / "wsp").read_text()
        result = self.wsp("upgrade", "--source", str(upstream), "--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("update", result.stdout)
        self.assertEqual(before, (self.ws / "bin" / "wsp").read_text())

    def test_upgrade_without_manifest_uses_the_release_tag_as_baseline(self):
        upstream = self.upstream_copy()
        result = self.wsp("upgrade", "--source", str(upstream))
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn('VERSION = "9.9.9"', (self.ws / "bin" / "wsp").read_text())
        self.assertIn("newer", (self.ws / "install.sh").read_text())

    def test_upgraded_cli_reports_the_new_version(self):
        upstream = self.upstream()
        self.seed()
        result = self.wsp("upgrade", "--source", str(upstream))
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        upgraded = self.box.run_path(self.ws / "bin" / "wsp", "--version", cwd=self.ws)
        self.assertEqual(upgraded.returncode, 0, upgraded.stderr)
        self.assertIn("9.9.9", upgraded.stdout)
        check = self.box.run_path(
            self.ws / "bin" / "wsp", "upgrade", "--check", "--source", str(upstream), cwd=self.ws
        )
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)


class DoctorTests(WspTestCase):
    def test_doctor_is_clean_on_a_healthy_workspace(self):
        self.box.add(self.ws)
        result = self.wsp("doctor")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("0 failure(s)", result.stdout)

    def test_doctor_fails_on_a_missing_url(self):
        self.box.add(self.ws)
        self.box.git("config", "-f", ".gitmodules", "submodule.proj.url", "", cwd=self.ws)
        result = self.wsp("doctor")
        self.assertEqual(result.returncode, 1)
        self.assertIn("missing url", result.stdout)

    def test_doctor_json_is_machine_readable(self):
        self.box.add(self.ws)
        payload = json.loads(self.wsp("doctor", "--json").stdout)
        self.assertEqual(payload["failures"], 0)
        self.assertTrue(any(check["check"] == "git available" for check in payload["checks"]))


class LifecycleTests(WspTestCase):
    def test_remove_cleans_entry_directory_and_cache(self):
        self.box.add(self.ws)
        result = self.wsp("remove", "proj", "--commit")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertNotIn("proj", self.gitmodules())
        self.assertFalse((self.ws / "proj").exists())
        self.assertFalse((self.ws / ".git" / "modules" / "proj").exists())
        self.assertNotIn("proj/", (self.ws / "README.md").read_text())

    def test_remove_refuses_to_discard_local_changes(self):
        self.box.add(self.ws)
        (self.ws / "proj" / "wip.txt").write_text("wip\n")
        result = self.wsp("remove", "proj")
        self.assertEqual(result.returncode, 1)
        self.assertIn("--force", result.stderr)

    def test_sync_reinitialises_after_deinit(self):
        self.box.add(self.ws)
        self.box.git("submodule", "deinit", "-f", "proj", cwd=self.ws)
        self.assertFalse((self.ws / "proj" / ".git").exists())
        result = self.wsp("sync", "--no-pull")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertTrue((self.ws / "proj" / ".git").exists())

    def test_convert_ssh_rewrites_gitmodules_and_origin(self):
        self.box.add(self.ws)
        self.box.git("config", "-f", ".gitmodules", "submodule.proj.url", "https://github.com/u/proj.git", cwd=self.ws)
        self.box.git("remote", "set-url", "origin", "https://github.com/u/proj.git", cwd=self.ws / "proj")

        result = self.wsp("convert-ssh")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("git@github.com:u/proj.git", self.gitmodules())
        origin = self.box.git("remote", "get-url", "origin", cwd=self.ws / "proj").stdout.strip()
        self.assertEqual(origin, "git@github.com:u/proj.git")

    def test_exec_runs_in_every_submodule(self):
        self.box.add(self.ws)
        result = self.wsp("exec", "--", "git", "rev-parse", "--abbrev-ref", "HEAD")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("== proj", result.stdout)
        self.assertIn("main", result.stdout)

    def test_path_prints_the_checkout(self):
        self.box.add(self.ws)
        result = self.wsp("path", "proj")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(Path(result.stdout.strip()), self.ws / "proj")

    def test_init_initialises_and_keeps_the_tree_current(self):
        self.box.add(self.ws)
        self.box.git("submodule", "deinit", "-f", "proj", cwd=self.ws)
        result = self.wsp("init")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertTrue((self.ws / "proj" / ".git").exists())
        self.assertEqual(self.wsp("tree", "--check").returncode, 0)

    def test_init_dry_run_does_not_write_the_manifest_or_customize(self):
        self.box.git("remote", "add", "origin", "git@github.com:me/myrepo.git", cwd=self.ws)
        (self.ws / "README.md").write_text(CUSTOMIZE_README)
        before = (self.ws / "README.md").read_text()
        result = self.wsp("--dry-run", "init", "--customize")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertFalse((self.ws / ".wsp-upstream.json").exists())
        self.assertEqual((self.ws / "README.md").read_text(), before)


class ShellInitTests(WspTestCase):
    def test_name_option_uses_the_alias(self):
        result = self.wsp("shell-init", "--name", "ws")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("ws()", result.stdout)
        self.assertIn("command ws path", result.stdout)
        self.assertNotIn("wsp()", result.stdout)


class ImportTests(WspTestCase):
    def fake_gh(
        self,
        payload: list[dict],
        auth_ok: bool = True,
        login_marker: Path | None = None,
        git_protocol: str | None = None,
    ) -> None:
        directory = self.box.tmp / "fake-gh"
        directory.mkdir(exist_ok=True)
        script = directory / "gh"
        marker_check = (
            f"Path({str(login_marker)!r}).exists()"
            if login_marker is not None
            else repr(auth_ok)
        )
        protocol_check = (
            "if sys.argv[1:4] == ['config', 'get', 'git_protocol']:\n"
            f"    print({git_protocol!r})\n"
            "    raise SystemExit(0)\n"
            if git_protocol is not None
            else ""
        )
        script.write_text(
            "#!/usr/bin/env python3\n"
            "import json, sys\n"
            "from pathlib import Path\n"
            "if sys.argv[1:3] == ['auth', 'status']:\n"
            f"    raise SystemExit(0 if {marker_check} else 1)\n"
            "if sys.argv[1:3] == ['auth', 'login']:\n"
            + (
                f"    Path({str(login_marker)!r}).write_text('ok')\n"
                if login_marker is not None
                else ""
            )
            + "    raise SystemExit(0)\n"
            + protocol_check
            + f"print(json.dumps({payload!r}))\n"
        )
        script.chmod(0o755)
        self.box.env["PATH"] = f"{directory}:{self.box.env['PATH']}"

    def hide_gh(self) -> None:
        directory = self.box.tmp / "no-gh"
        directory.mkdir(exist_ok=True)
        git = shutil.which("git")
        assert git
        os.symlink(git, directory / "git")
        self.box.env["PATH"] = str(directory)

    def fake_package_manager(self, payload: list[dict], marker: Path) -> None:
        directory = self.box.tmp / "no-gh"
        directory.mkdir(exist_ok=True)
        git = shutil.which("git")
        assert git
        os.symlink(git, directory / "git")
        template = directory / "gh-template"
        template.write_text(
            f"#!{sys.executable}\n"
            "import json, sys\n"
            "from pathlib import Path\n"
            "marker = Path(" + repr(str(marker)) + ")\n"
            "if sys.argv[1:3] == ['auth', 'status']:\n"
            "    raise SystemExit(0 if marker.exists() else 1)\n"
            "if sys.argv[1:3] == ['auth', 'login']:\n"
            "    marker.write_text('ok')\n"
            "    raise SystemExit(0)\n"
            f"print(json.dumps({payload!r}))\n"
        )
        template.chmod(0o755)
        apt = directory / "apt-get"
        apt.write_text(
            f"#!{sys.executable}\n"
            "import os, shutil, sys\n"
            "if sys.argv[1] == 'update':\n"
            "    raise SystemExit(0)\n"
            "if sys.argv[1] == 'install':\n"
            "    here = os.path.dirname(os.path.abspath(__file__))\n"
            "    target = os.path.join(here, 'gh')\n"
            "    shutil.copy2(os.path.join(here, 'gh-template'), target)\n"
            "    os.chmod(target, 0o755)\n"
            "    raise SystemExit(0)\n"
            "raise SystemExit(1)\n"
        )
        apt.chmod(0o755)
        sudo = directory / "sudo"
        sudo.write_text(
            f"#!{sys.executable}\n"
            "import os, sys\n"
            "os.execvp(sys.argv[1], sys.argv[1:])\n"
        )
        sudo.chmod(0o755)
        self.box.env["PATH"] = str(directory)

    def repo_json(self, name: str, path: Path, **overrides) -> dict:
        item = {
            "name": name,
            "nameWithOwner": f"me/{name}",
            "sshUrl": str(path),
            "url": str(path),
            "isPrivate": False,
            "isFork": False,
            "isArchived": False,
            "isTemplate": False,
            "defaultBranchRef": {"name": "main"},
        }
        item.update(overrides)
        return item

    def test_import_dry_run_filters_and_never_touches_gitmodules(self):
        alpha = self.box.repo("alpha")
        beta = self.box.repo("beta")
        gamma = self.box.repo("gamma")
        archived = self.box.repo("archived")
        template = self.box.repo("template")
        self.fake_gh(
            [
                self.repo_json("alpha", alpha),
                self.repo_json("beta", beta, isPrivate=True),
                self.repo_json("gamma", gamma, isFork=True),
                self.repo_json("archived", archived, isArchived=True),
                self.repo_json("template", template, isTemplate=True),
                self.repo_json(".github", self.box.tmp / "dotgithub"),
                self.repo_json("workspace", self.box.tmp / "other-workspace"),
            ]
        )

        result = self.wsp(
            "import", "--owner", "me", "--source", "gh", "--yes", "--dry-run", "--verbose"
        )
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("+ alpha", result.stdout)
        self.assertIn("+ beta", result.stdout)
        self.assertIn("fork (use --include-forks)", result.stdout)
        self.assertIn("archived (use --include-archived)", result.stdout)
        self.assertIn("template (use --include-templates)", result.stdout)
        self.assertIn("hidden repository", result.stdout)
        self.assertIn("this workspace", result.stdout)
        self.assertEqual(self.gitmodules(), "")

    def test_import_adds_and_commits_the_selected_repositories(self):
        alpha = self.box.repo("alpha")
        beta = self.box.repo("beta")
        self.fake_gh([self.repo_json("alpha", alpha), self.repo_json("beta", beta)])

        result = self.wsp("import", "--owner", "me", "--source", "gh", "--yes", "--commit")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        content = self.gitmodules()
        self.assertIn('[submodule "alpha"]', content)
        self.assertIn('[submodule "beta"]', content)
        self.assertTrue((self.ws / "alpha" / "README.md").is_file())
        self.assertTrue((self.ws / "beta" / "README.md").is_file())
        self.assertEqual(self.wsp("tree", "--check").returncode, 0)
        log = self.box.git("log", "-1", "--format=%s", cwd=self.ws).stdout.strip()
        self.assertEqual(log, "chore: import 2 GitHub repositories")

    def test_import_into_a_subdirectory_creates_nested_submodules(self):
        alpha = self.box.repo("alpha")
        beta = self.box.repo("beta")
        self.fake_gh([self.repo_json("alpha", alpha), self.repo_json("beta", beta)])

        result = self.wsp(
            "import", "--owner", "me", "--source", "gh", "--yes", "--into", "tools", "--commit"
        )
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        content = self.gitmodules()
        self.assertIn('[submodule "tools/alpha"]', content)
        self.assertIn('[submodule "tools/beta"]', content)
        self.assertTrue((self.ws / "tools" / "alpha" / "README.md").is_file())
        self.assertTrue((self.ws / "tools" / "beta" / "README.md").is_file())
        text = (self.ws / "README.md").read_text()
        self.assertIn("├─ tools/", text)
        self.assertIn("│  ├─ alpha/", text)
        self.assertIn("│  └─ beta/", text)
        self.assertEqual(self.wsp("tree", "--check").returncode, 0)
        payload = json.loads(self.wsp("status", "--json").stdout)
        self.assertEqual([item["path"] for item in payload["submodules"]], ["tools/alpha", "tools/beta"])

    def test_import_json_reports_the_target_path(self):
        alpha = self.box.repo("alpha")
        self.fake_gh([self.repo_json("alpha", alpha)])
        payload = json.loads(
            self.wsp("import", "--owner", "me", "--source", "gh", "--into", "tools", "--json").stdout
        )
        self.assertEqual(payload["into"], "tools")
        self.assertEqual(payload["selected"][0]["path"], "tools/alpha")

    def test_import_include_filters_by_name_or_full_name(self):
        alpha = self.box.repo("alpha")
        beta = self.box.repo("beta")
        self.fake_gh([self.repo_json("alpha", alpha), self.repo_json("beta", beta)])

        payload = json.loads(
            self.wsp("import", "--owner", "me", "--source", "gh", "--include", "me/alpha", "--json").stdout
        )
        self.assertEqual([item["name"] for item in payload["selected"]], ["alpha"])
        self.assertTrue(any(item["name"] == "beta" and item["reason"] == "not included" for item in payload["skipped"]))

    def test_import_can_split_personal_and_work_folders(self):
        alpha = self.box.repo("alpha")
        beta = self.box.repo("beta")
        self.fake_gh([self.repo_json("alpha", alpha), self.repo_json("beta", beta)])

        personal = self.wsp(
            "import", "--owner", "me", "--source", "gh", "--into", "personal", "--include", "alpha", "--yes", "--commit"
        )
        work = self.wsp(
            "import", "--owner", "me", "--source", "gh", "--into", "work", "--include", "beta", "--yes", "--commit"
        )
        self.assertEqual(personal.returncode, 0, personal.stderr + personal.stdout)
        self.assertEqual(work.returncode, 0, work.stderr + work.stdout)
        self.assertTrue((self.ws / "personal" / "alpha" / "README.md").is_file())
        self.assertTrue((self.ws / "work" / "beta" / "README.md").is_file())
        self.assertIn('[submodule "personal/alpha"]', self.gitmodules())
        self.assertIn('[submodule "work/beta"]', self.gitmodules())
        self.assertEqual(self.wsp("tree", "--check").returncode, 0)

    def test_import_ssh_host_rewrites_clone_urls(self):
        alpha = self.box.repo("alpha")
        self.fake_gh(
            [self.repo_json("alpha", alpha, sshUrl="git@github.com:me/alpha.git")]
        )
        payload = json.loads(
            self.wsp(
                "import", "--owner", "me", "--source", "gh", "--ssh", "--ssh-host", "github-work", "--json"
            ).stdout
        )
        self.assertEqual(payload["protocol"], "ssh")
        self.assertEqual(payload["ssh_host"], "github-work")
        self.assertEqual(payload["selected"][0]["url"], "git@github-work:me/alpha.git")

    def test_import_rejects_an_unsafe_into_path_before_network(self):
        result = self.wsp("import", "--into", "../escape", "--source", "api", "--json")
        self.assertEqual(result.returncode, 1)
        self.assertIn("invalid", result.stderr.lower())

    def test_import_rejects_ssh_host_with_https(self):
        result = self.wsp(
            "import", "--source", "api", "--https", "--ssh-host", "github-work", "--json"
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("ssh-host", result.stderr)

    def test_import_json_is_a_plan(self):
        alpha = self.box.repo("alpha")
        beta = self.box.repo("beta")
        self.fake_gh([self.repo_json("alpha", alpha), self.repo_json("beta", beta)])
        result = self.wsp("import", "--owner", "me", "--source", "gh", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["owner"], "me")
        self.assertEqual([item["name"] for item in payload["selected"]], ["alpha", "beta"])
        self.assertEqual(payload["protocol"], "https")

    def test_import_can_include_forks_and_exclude_names(self):
        alpha = self.box.repo("alpha")
        gamma = self.box.repo("gamma")
        self.fake_gh([self.repo_json("alpha", alpha), self.repo_json("gamma", gamma, isFork=True)])
        result = self.wsp(
            "import", "--owner", "me", "--source", "gh", "--include-forks", "--exclude", "gamma", "--json"
        )
        payload = json.loads(result.stdout)
        self.assertEqual([item["name"] for item in payload["selected"]], ["alpha"])
        self.assertTrue(any(item["name"] == "gamma" and item["reason"] == "excluded" for item in payload["skipped"]))

    def test_import_skips_existing_submodules(self):
        self.box.add(self.ws, "alpha")
        alpha = self.box.tmp / "alpha"
        beta = self.box.repo("beta")
        self.fake_gh([self.repo_json("alpha", alpha), self.repo_json("beta", beta)])
        result = self.wsp("import", "--owner", "me", "--source", "gh", "--json")
        payload = json.loads(result.stdout)
        self.assertEqual([item["name"] for item in payload["selected"]], ["beta"])
        self.assertTrue(any(item["name"] == "alpha" and "already" in item["reason"] for item in payload["skipped"]))

    def test_import_api_source_uses_the_rest_api(self):
        payload = [
            {
                "name": "alpha",
                "full_name": "me/alpha",
                "ssh_url": "git@github.com:me/alpha.git",
                "clone_url": "https://github.com/me/alpha.git",
                "default_branch": "main",
                "private": False,
                "fork": False,
                "archived": False,
                "is_template": False,
            }
        ]

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path.startswith("/user"):
                    data = {"login": "me"} if self.path == "/user" else payload
                else:
                    self.send_error(404)
                    return
                body = json.dumps(data).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(lambda: (server.shutdown(), server.server_close()))
        self.box.env["WSP_GITHUB_API"] = f"http://127.0.0.1:{server.server_address[1]}"
        self.box.env["GH_TOKEN"] = "test-token"

        result = self.wsp("import", "--owner", "me", "--source", "api", "--json")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        plan = json.loads(result.stdout)
        self.assertEqual([item["name"] for item in plan["selected"]], ["alpha"])

    def test_import_gh_missing_in_noninteractive_mode_explains(self):
        self.hide_gh()
        result = self.wsp("import", "--owner", "me", "--source", "gh", "--json")
        self.assertEqual(result.returncode, 1)
        self.assertIn("not installed", result.stderr)

    def test_import_gh_unauthenticated_in_noninteractive_mode_explains(self):
        self.fake_gh([], auth_ok=False)
        result = self.wsp("import", "--owner", "me", "--source", "gh", "--json")
        self.assertEqual(result.returncode, 1)
        self.assertIn("not logged in", result.stderr)

    def test_import_auto_falls_back_to_the_api_when_gh_is_missing(self):
        self.hide_gh()
        payload = [
            {
                "name": "alpha",
                "full_name": "me/alpha",
                "ssh_url": "git@github.com:me/alpha.git",
                "clone_url": "https://github.com/me/alpha.git",
                "default_branch": "main",
                "private": False,
                "fork": False,
                "archived": False,
                "is_template": False,
            }
        ]

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if not self.path.startswith("/users/me/repos"):
                    self.send_error(404)
                    return
                body = json.dumps(payload).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(lambda: (server.shutdown(), server.server_close()))
        self.box.env["WSP_GITHUB_API"] = f"http://127.0.0.1:{server.server_address[1]}"

        result = self.wsp("import", "--owner", "me", "--source", "auto", "--json")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        plan = json.loads(result.stdout)
        self.assertEqual([item["name"] for item in plan["selected"]], ["alpha"])

    def test_import_uses_gh_configured_ssh_protocol(self):
        alpha = self.box.repo("alpha")
        self.fake_gh([self.repo_json("alpha", alpha)], git_protocol="ssh")
        result = self.wsp("import", "--owner", "me", "--source", "gh", "--json")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["protocol"], "ssh")
        self.assertEqual(payload["selected"][0]["url"], str(alpha))

    def test_import_yes_starts_the_gh_login_and_uses_ssh(self):
        alpha = self.box.repo("alpha")
        marker = self.box.tmp / "gh-login"
        self.fake_gh(
            [self.repo_json("alpha", alpha)],
            auth_ok=False,
            login_marker=marker,
        )
        master, slave = pty.openpty()
        try:
            result = subprocess.run(
                [
                    sys.executable,
                    str(CLI),
                    "--root",
                    str(self.ws),
                    "import",
                    "--owner",
                    "me",
                    "--source",
                    "gh",
                    "--yes",
                    "--commit",
                ],
                cwd=str(self.ws),
                env=self.box.env,
                stdin=slave,
                check=False,
                capture_output=True,
                text=True,
                timeout=60,
            )
        finally:
            os.close(master)
            os.close(slave)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertTrue(marker.is_file())
        self.assertIn("(ssh)", result.stdout)
        self.assertIn('[submodule "alpha"]', self.gitmodules())

    def test_import_yes_installs_gh_when_it_is_missing(self):
        marker = self.box.tmp / "gh-login"
        self.fake_package_manager([], marker)
        master, slave = pty.openpty()
        try:
            result = subprocess.run(
                [
                    sys.executable,
                    str(CLI),
                    "--root",
                    str(self.ws),
                    "import",
                    "--owner",
                    "me",
                    "--source",
                    "gh",
                    "--yes",
                ],
                cwd=str(self.ws),
                env=self.box.env,
                stdin=slave,
                check=False,
                capture_output=True,
                text=True,
                timeout=60,
            )
        finally:
            os.close(master)
            os.close(slave)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("installed the GitHub CLI", result.stdout)
        self.assertTrue(marker.is_file())
        self.assertIn("nothing to import", result.stdout)


class InstallerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="wsp-install-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.home = self.tmp / "home"
        self.bin = self.tmp / "bin"
        self.data = self.tmp / "data"
        for path in (self.home, self.bin, self.data):
            path.mkdir()
        (self.home / ".bashrc").write_text("# rc\n")
        self.env = {
            **os.environ,
            "HOME": str(self.home),
            "XDG_DATA_HOME": str(self.data),
            "PATH": f"{self.bin}:{os.environ.get('PATH', '')}",
            "NO_COLOR": "1",
        }

    def install(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["bash", str(ROOT / "install.sh"), *args],
            env=self.env,
            check=False,
            capture_output=True,
            text=True,
        )

    def test_custom_name_shell_hook_and_uninstall(self):
        result = self.install(
            "--name", "ws", "--prefix", str(self.bin), "--yes", "--shell-init"
        )
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        target = self.bin / "ws"
        self.assertTrue(target.is_file())
        self.assertIn('WSP_PROGRAM="ws"', target.read_text())

        version = subprocess.run(
            [str(target), "--version"], env=self.env, check=False, capture_output=True, text=True
        )
        self.assertEqual(version.returncode, 0, version.stderr)
        self.assertIn(f"ws {CURRENT}", version.stdout)

        init = subprocess.run(
            [str(target), "shell-init"], env=self.env, check=False, capture_output=True, text=True
        )
        self.assertIn("ws()", init.stdout)
        self.assertIn("command ws path", init.stdout)

        completion = self.data / "bash-completion" / "completions" / "ws"
        self.assertTrue(completion.is_file())
        self.assertIn("complete -F _wsp ws", completion.read_text())
        self.assertIn('eval "$(ws shell-init --name ws)"', (self.home / ".bashrc").read_text())
        state = json.loads((self.data / "wsp" / "install.json").read_text())
        self.assertEqual(state["name"], "ws")
        self.assertEqual(state["prefix"], str(self.bin))

        removed = self.install("--uninstall", "--yes")
        self.assertEqual(removed.returncode, 0, removed.stderr + removed.stdout)
        self.assertFalse(target.exists())
        self.assertFalse(completion.exists())
        self.assertNotIn("shell-init", (self.home / ".bashrc").read_text())

    def test_python_refusal_is_clear(self):
        result = self.install(
            "--python", "/definitely/missing/python3.11",
            "--no-install-python", "--prefix", str(self.bin), "--yes",
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("not Python 3.11", result.stderr)

    def test_help_mentions_rename_and_uninstall(self):
        result = self.install("--help")
        self.assertEqual(result.returncode, 0)
        self.assertIn("--name", result.stdout)
        self.assertIn("--uninstall", result.stdout)


if __name__ == "__main__":
    unittest.main()
