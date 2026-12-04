"""Tests for bin/wsp. Real git repositories, no mocks, no network."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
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
        for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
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
        self.prepare("git@github.com:me/workspace_template.git")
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


if __name__ == "__main__":
    unittest.main()
