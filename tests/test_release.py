"""Exercise release generation locally without any publication or authentication."""
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import release


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        self.meta = json.loads((ROOT / "release/metadata.json").read_bytes())
        self.commit = "1" * 64

    def test_consistent_tag_and_draft(self):
        for sha in ("a" * 40, self.commit):
            bodies = release.payloads(self.meta, sha)
            tag, draft = bodies["tag.json"], bodies["release.json"]
            self.assertEqual(tag, {"ref": "refs/tags/v" + self.meta["version"], "sha": sha})
            self.assertEqual(tag["ref"], "refs/tags/" + draft["tag_name"])
            self.assertEqual(draft["target_commitish"], sha)
            self.assertIs(draft["draft"], True)
            self.assertIs(draft["prerelease"], True)

    def test_reject_invalid_inputs(self):
        for sha in ["main", "ab12", "Z" * 40, "1" * 48]:
            with self.assertRaises(ValueError):
                release.payloads(self.meta, sha)
        for data in [{"version": "../outside"}, {"name": "mismatch"}, {"body": ""}]:
            with self.assertRaises(ValueError):
                release.payloads(dict(self.meta, **data), self.commit)

    def test_git_reads_original_objects(self):
        with patch.object(release.subprocess, "check_output") as run:
            release.git("rev-parse", "HEAD")
            run.assert_called_once_with(
                ["git", "--no-replace-objects", "rev-parse", "HEAD"], cwd=ROOT
            )

    def test_committed_package(self):
        commit = release.git("rev-parse", "--verify", "HEAD^{commit}").decode().strip()
        meta = json.loads(release.git("show", f"{commit}:release/metadata.json"))
        data = release.package(commit, meta["version"])
        expected = ["ishikawa-analysis/" + name for name in (
            "SKILL.md", "references/example.md", "references/model.md"
        )]
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.assertCountEqual(archive.namelist(), expected)
            self.assertIsNone(archive.testzip())
            for name in expected:
                original = release.git("show", f"{commit}:skills/{name}")
                self.assertTrue(archive.read(name) == original, name)

    def test_redirected_build_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            with patch.object(release, "ROOT", folder), \
                    patch.object(release, "git", side_effect=[
                        self.commit.encode(), json.dumps(self.meta).encode()
                    ]), patch.object(release, "package", return_value=b""), \
                    patch.object(Path, "resolve", return_value=folder / "outside"):
                with self.assertRaises(ValueError):
                    release.main()
            self.assertFalse((folder / "build").exists())

    def test_build_and_readback(self):
        # Use the checked-out public files as fixtures, with no actual Git writes.
        blobs = {str(i): (ROOT / "skills" / release.SKILL / name).read_bytes()
                 for i, name in enumerate(release.FILES)}
        tree = b"".join(f"100644 blob {i}\tskills/{release.SKILL}/{name}\0".encode()
                        for i, name in enumerate(release.FILES))

        def git(*args):
            if args[0] == "rev-parse":
                return self.commit.encode()
            if args[0] == "show":
                return json.dumps(self.meta).encode()
            if args[0] == "ls-tree":
                return tree
            if args[0] == "cat-file":
                return blobs[args[2]]
            self.fail(args)

        with tempfile.TemporaryDirectory() as tmp, patch.object(release, "git", git), \
                patch.object(release, "ROOT", Path(tmp).resolve()), redirect_stdout(io.StringIO()):
            release.main()
            release.main()
            out = release.ROOT / "build" / ("v" + self.meta["version"]) / self.commit
            for line in (out / "SHA256SUMS").read_text().splitlines():
                digest, name = line.split("  ")
                self.assertEqual(digest, hashlib.sha256((out / name).read_bytes()).hexdigest())
            with zipfile.ZipFile(out / (release.SKILL + ".zip")) as archive:
                self.assertEqual(len(archive.namelist()), 3)
                for i, name in enumerate(release.FILES):
                    self.assertEqual(archive.read(release.SKILL + "/" + name), blobs[str(i)])
            (out / "tag.json").write_bytes(b"do not overwrite")
            with self.assertRaises(FileExistsError):
                release.main()
            tree += b"100644 blob 4\tskills/ishikawa-analysis/extra.txt\0"
            with self.assertRaises(ValueError):
                release.package(self.commit, self.meta["version"])


if __name__ == "__main__":
    unittest.main()
