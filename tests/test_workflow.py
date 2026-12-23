from __future__ import annotations

import http.client
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"


def child_env() -> dict:
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def run_cmd(*args: str | Path, check: bool = True) -> subprocess.CompletedProcess:
    cmd = [sys.executable, *[str(a) for a in args]]
    return subprocess.run(cmd, cwd=str(ROOT), env=child_env(), text=True,
                          capture_output=True, check=check, timeout=180)


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class WorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="exam-prep-test-")
        cls.tmp = Path(cls._tmp.name)
        cls.demo = cls.tmp / "demo"
        proc = run_cmd(ROOT / "examples" / "build_demo.py", "--dest", cls.demo)
        if "Demo ready" not in proc.stdout:
            raise AssertionError(proc.stdout + proc.stderr)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_generated_project_contents(self):
        bank = json.loads((self.demo / "data" / "bank" / "questions.json").read_text(encoding="utf-8"))
        self.assertEqual(bank["meta"]["total"], 6)
        self.assertEqual(len(bank["questions"]), 6)
        ids = [q["id"] for q in bank["questions"]]
        self.assertEqual(ids, [f"q{i:04d}" for i in range(1, 7)])

        topics = json.loads((self.demo / "data" / "topics.json").read_text(encoding="utf-8"))["topics"]
        self.assertIn("security", topics)
        self.assertIn("ingestion", topics)

        notes = json.loads((self.demo / "content" / "index.json").read_text(encoding="utf-8"))
        doc_count = sum(len(source["docs"]) for source in notes["sources"])
        self.assertEqual(doc_count, 3)

        manifest = json.loads((self.demo / "extracted" / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(len(manifest), 1)
        self.assertEqual(manifest[0]["kind"], "text")
        self.assertTrue((self.demo / manifest[0]["out"] if Path(manifest[0]["out"]).is_absolute()
                         else self.demo / "extracted" / f"{manifest[0]['stem']}.md").exists())

        config = json.loads((self.demo / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(config["host"], "127.0.0.1")
        self.assertRegex(config["app_id"], r"^examprep-[0-9a-f]{12}$")

        for rel in ("start.py", "tools/build_bank.py", "tools/common.py", "tools/doctor.py",
                    "web/vendor/LICENSES.txt", "assets/icon/icon.icns", "assets/icon/icon.ico"):
            self.assertTrue((self.demo / rel).exists(), rel)

    def test_bundled_tools_run_without_repository(self):
        run_cmd(self.demo / "tools" / "build_notes.py", "--content", self.demo / "content")
        proc = run_cmd(self.demo / "tools" / "doctor.py", self.demo)
        self.assertIn("自检通过", proc.stdout)

    def test_deduplication_and_string_tags(self):
        work = self.tmp / "dedupe-project"
        run_cmd(SCRIPTS / "scaffold.py", "--dest", work, "--name", "Dedupe Test",
                "--no-icon", "--no-launcher", "--no-desktop")
        payload = [
            {
                "stem": "A sufficiently long duplicate question for testing?",
                "options": ["Yes", "No"],
                "answer": "A",
                "tags": "Alpha, Beta",
            },
            {
                "stem": "A sufficiently long duplicate question for testing?",
                "options": ["Yes", "No"],
                "answer": "A",
                "tags": ["Alpha"],
            },
            {
                "stem": "A second distinct question that survives validation?",
                "options": ["One", "Two", "Three"],
                "answer": ["B", "C"],
                "type": "multiple",
                "tags": ["Beta"],
            },
        ]
        input_file = self.tmp / "questions.json"
        input_file.write_text(json.dumps(payload), encoding="utf-8")
        run_cmd(SCRIPTS / "build_bank.py", input_file, "--project", work)

        bank = json.loads((work / "data" / "bank" / "questions.json").read_text(encoding="utf-8"))
        self.assertEqual(bank["meta"]["total"], 2)
        self.assertGreaterEqual(len(bank["questions"][0]["tags"]), 2)
        self.assertEqual(bank["questions"][1]["type"], "multiple")

    def test_scaffold_force_preserves_user_state(self):
        work = self.tmp / "preserve-project"
        run_cmd(SCRIPTS / "scaffold.py", "--dest", work, "--name", "Preserve Test",
                "--no-icon", "--no-launcher", "--no-desktop")
        (work / "data" / "sentinel.txt").write_text("keep", encoding="utf-8")
        (work / "web" / "custom.txt").write_text("keep", encoding="utf-8")
        run_cmd(SCRIPTS / "scaffold.py", "--dest", work, "--name", "Preserve Test",
                "--no-icon", "--no-launcher", "--no-desktop", "--force")
        self.assertEqual((work / "data" / "sentinel.txt").read_text(encoding="utf-8"), "keep")
        self.assertTrue((work / "web" / "custom.txt").exists())

    def test_logo_generation_outputs_native_icon_formats(self):
        out = self.tmp / "logo-icons"
        run_cmd(SCRIPTS / "make_icon.py", "--out", out, "--logo", ROOT / "assets" / "icon.png")
        for name in ("icon.png", "icon.icns", "icon.ico", "favicon.svg"):
            self.assertTrue((out / name).exists(), name)
            self.assertGreater((out / name).stat().st_size, 0)

    def test_theme_is_flat_and_validates_overrides(self):
        theme = (self.demo / "web" / "theme.css").read_text(encoding="utf-8")
        self.assertNotIn("gradient", theme.lower())
        self.assertIn("--blue:", theme)
        proc = run_cmd(SCRIPTS / "apply_theme.py", self.demo, "--json", '{"blue":"red;}</style>"}',
                       check=False)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("不合法", proc.stderr + proc.stdout)

    def test_http_security_headers_and_static_traversal(self):
        port = free_port()
        proc = subprocess.Popen(
            [sys.executable, str(self.demo / "server" / "app.py"), "--port", str(port),
             "--no-runtime-file"],
            cwd=str(self.demo), env=child_env(), stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        base = f"http://127.0.0.1:{port}"
        try:
            ready = False
            for _ in range(80):
                try:
                    with urllib.request.urlopen(base + "/api/status", timeout=0.5) as response:
                        if response.status == 200:
                            ready = True
                            break
                except Exception:
                    time.sleep(0.1)
            self.assertTrue(ready, "local server did not start")

            with urllib.request.urlopen(base + "/", timeout=2) as response:
                self.assertEqual(response.status, 200)
                csp = response.headers.get("Content-Security-Policy", "")
                self.assertIn("script-src 'self'", csp)
                self.assertEqual(response.headers.get("X-Frame-Options"), "DENY")

            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
            conn.request("GET", "/..%2fconfig.json")
            response = conn.getresponse()
            response.read()
            self.assertEqual(response.status, 403)
            conn.close()
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


if __name__ == "__main__":
    unittest.main()
