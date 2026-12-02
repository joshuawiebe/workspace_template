"""Tests for the dev-only release helper (tests/release.py)."""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

from test_wsp import Sandbox

RELEASE = Path(__file__).with_name("release.py")


def load_release():
    spec = importlib.util.spec_from_file_location("wsp_release", RELEASE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ReleaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.box = Sandbox()
        self.addCleanup(self.box.cleanup)
        self.release = load_release()
        self.addCleanup(setattr, self.release, "ROOT", self.release.ROOT)

    def test_product_tree_excludes_tests_and_the_test_workflow(self):
        repo = self.box.tmp / "product"
        repo.mkdir()
        self.box.git("init", "-b", "main", cwd=repo)
        self.box.git("config", "user.name", "Test", cwd=repo)
        self.box.git("config", "user.email", "test@example.com", cwd=repo)
        (repo / "bin").mkdir()
        (repo / "bin" / "wsp").write_text('VERSION = "1.0.0"\n')
        (repo / "tests").mkdir()
        (repo / "tests" / "test_wsp.py").write_text("# test\n")
        (repo / ".github" / "workflows").mkdir(parents=True)
        (repo / ".github" / "workflows" / "test.yml").write_text("name: tests\n")
        (repo / ".github" / "workflows" / "nightly-update.yml").write_text("name: nightly\n")
        (repo / "README.md").write_text("# x\n")
        self.box.git("add", "-A", cwd=repo)
        self.box.git("commit", "-m", "init", cwd=repo)

        self.release.ROOT = repo
        tree = self.release.product_tree()
        listing = self.box.git("ls-tree", "-r", "--name-only", tree, cwd=repo).stdout
        self.assertIn("bin/wsp", listing)
        self.assertIn("README.md", listing)
        self.assertIn(".github/workflows/nightly-update.yml", listing)
        self.assertNotIn("tests/", listing)
        self.assertNotIn("test.yml", listing)
