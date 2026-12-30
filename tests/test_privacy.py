"""Synthetic inputs only. The integration test owns a disposable Git index."""
from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import check_privacy as screen


class PrivacyTest(unittest.TestCase):
    def check(self):
        output = io.StringIO()
        with redirect_stdout(output):
            status = screen.main()
        return status, output.getvalue()

    def test_text_and_paths(self):
        email = "fiction" + "@" + "sample.invalid"
        for name, value, rule, line in (
            ("notes.md", "Q:" + r"\Users" + r"\Fiction\sample", "HOME", 2),
            ("notes.md", "Q:" + r"\\Users" + r"\\Fiction", "HOME", 2),
            ("notes.md", "/" + "home/fiction", "HOME", 2),
            ("notes.md", "/" + "Users/fiction", "HOME", 2),
            ("notes.md", email, "EMAIL", 2),
            (email + ".md", "", "EMAIL", 0),
            ("notes.md", "ghp_" + "x" * 32, "KEY", 2),
            ("notes.md", "-----BEGIN " + "RSA PRIVATE KEY-----", "KEY", 2),
            ("notes.md", '"api_key": "' + "x" * 16 + '"', "KEY", 2),
            ("notes.json", '{"api_key":\n  "' + "x" * 16 + '"}', "KEY", 2),
            ("notes.yml", "api_key:\r\n  " + "x" * 16, "KEY", 2),
            ("notes.md", "\0", "BINARY_OR_POINTER", 0),
            ("notes.bin", "", "TYPE", 0),
            ("local/notes.md", "", "PRIVATE_PATH", 0),
            ("docs/.env.md", "", "PRIVATE_PATH", 0),
            ("docs/PRIVATE/notes.md", "", "PRIVATE_PATH", 0),
            ("docs/notes.zip.md", "", "PRIVATE_PATH", 0),
        ):
            with self.subTest(rule=rule):
                entry = b"100644 " + b"a" * 40 + b" 0\t" + name.encode() + b"\0"
                data = ("example\n" + value).encode()
                with patch.object(screen, "git", side_effect=[entry, data]):
                    self.assertEqual(self.check(), (1, f"{rule} file=1 line={line}\n"))

    def test_empty_or_unreadable_index(self):
        for result in (b"", b"truncated", OSError("suppressed")):
            with patch.object(screen, "git", side_effect=[result]):
                self.assertEqual(self.check(), (2, "INCOMPLETE file=0\n"))

    def test_refuse_redirected_index_or_parent_repository(self):
        for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
                    "GIT_OBJECT_DIRECTORY"):
            with self.subTest(key=key), patch.dict(os.environ, {key: "other"}), \
                    patch.object(screen, "git") as run:
                self.assertEqual(self.check(), (2, "INCOMPLETE file=0\n"))
                run.assert_not_called()
        with tempfile.TemporaryDirectory() as tmp, patch.object(screen, "ROOT", Path(tmp)), \
                patch.object(screen, "git") as run:
            self.assertEqual(self.check(), (2, "INCOMPLETE file=0\n"))
            run.assert_not_called()

    def test_read_failure_does_not_hide_later_findings(self):
        index = b"".join(b"100644 " + 40 * n + b" 0\t" + n + b".md\0" for n in [b"a", b"b"])
        with patch.object(screen, "git", side_effect=[index, b"\xff", b"ghp_" + b"x" * 32]):
            self.assertEqual(self.check(), (2, "INCOMPLETE file=1\nKEY file=2 line=1\n"))

    def test_link_submodule_and_conflict(self):
        for mode, stage in (("120000", 0), ("160000", 0), ("100644", 2)):
            entry = f"{mode} {'a' * 40} {stage}\tfiction.md\0".encode()
            with patch.object(screen, "git", side_effect=[entry]):
                self.assertEqual(self.check(), (1, "MODE_OR_CONFLICT file=1 line=0\n"))

    def test_real_index_and_redacted_git_failure(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        with tempfile.TemporaryDirectory() as tmp, patch.object(screen, "ROOT", Path(tmp)), \
                patch.dict(os.environ, env, clear=True):
            def git(*args, data=b""):
                return subprocess.check_output(["git", *args], cwd=tmp, input=data,
                                               stderr=subprocess.DEVNULL).strip().decode()

            def stage(oid):
                git("update-index", "--add", "--cacheinfo", "100644", oid, "fiction.md")

            git("init", "-q", "--template=")
            safe = "Открытый пример".encode()
            suspect = b"fiction" + b"@" + b"sample.invalid"
            path = Path(tmp) / "fiction.md"
            path.write_bytes(suspect)
            oid = git("hash-object", "-w", "--stdin", data=safe)
            stage(oid)
            self.assertEqual(self.check(), (0, "OK files=1\n"))
            path.write_bytes(safe)
            stage(git("hash-object", "-w", "--stdin", data=suspect))
            self.assertEqual(self.check(), (1, "EMAIL file=1 line=1\n"))
            stage("1" * len(oid))
            self.assertEqual(self.check(), (2, "INCOMPLETE file=1\n"))


if __name__ == "__main__":
    unittest.main()
