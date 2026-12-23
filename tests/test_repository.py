from __future__ import annotations

import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IGNORED_DIRS = {".git", "__pycache__", "vendor", ".venv", ".demo"}
TEXT_SUFFIXES = {".md", ".py", ".js", ".css", ".html", ".json", ".yml", ".yaml", ".toml", ".txt", ".svg"}
PRIVATE_MARKERS = ("WorkBuddy", "_skillhub_meta", "openplatform-cdn.codebuddy.cn", "skill_platform_")


def tracked_text_files():
    for path in ROOT.rglob("*"):
        if not path.is_file() or any(part in IGNORED_DIRS for part in path.parts):
            continue
        if path.suffix.lower() in TEXT_SUFFIXES:
            yield path


class RepositoryTests(unittest.TestCase):
    def test_required_repository_files(self):
        for rel in ("README.md", "README.zh-CN.md", "SKILL.md", "LICENSE",
                    "CHANGELOG.md", "CONTRIBUTING.md", "SECURITY.md",
                    "THIRD_PARTY_NOTICES.md", "CITATION.cff", ".gitignore",
                    ".editorconfig", ".gitattributes", "agents/openai.yaml",
                    "assets/architecture.svg", ".github/workflows/ci.yml"):
            self.assertTrue((ROOT / rel).is_file(), rel)

    def test_skill_entrypoint_and_references(self):
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\n"))
        self.assertIn("name: exam-prep-assistant", text)
        self.assertIn("description:", text)
        refs = sorted(set(re.findall(r"references/[a-z0-9-]+\.md", text)))
        self.assertGreaterEqual(len(refs), 5)
        for rel in refs:
            self.assertTrue((ROOT / rel).is_file(), rel)

    def test_no_private_marketplace_metadata_or_zip_template(self):
        self.assertFalse((ROOT / "_skillhub_meta.json").exists())
        self.assertFalse((ROOT / "assets" / "app-template.zip").exists())
        for path in tracked_text_files():
            if path.resolve() == Path(__file__).resolve():
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for marker in PRIVATE_MARKERS:
                self.assertNotIn(marker, text, f"{marker} found in {path}")

    def test_python_sources_compile(self):
        for path in list((ROOT / "scripts").glob("*.py")) + list((ROOT / "template").rglob("*.py")) + list((ROOT / "tests").glob("*.py")) + list((ROOT / "examples").glob("*.py")):
            compile(path.read_text(encoding="utf-8"), str(path), "exec")

    def test_javascript_syntax(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")
        for rel in ("template/web/app.js",):
            proc = subprocess.run([node, "--check", str(ROOT / rel)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_template_css_has_no_gradients(self):
        for path in (ROOT / "template" / "web").glob("*.css"):
            self.assertNotIn("gradient", path.read_text(encoding="utf-8").lower(), str(path))


if __name__ == "__main__":
    unittest.main()
