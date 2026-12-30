"""Exercise the released CLI against generated records. No network or model calls."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("score.py").resolve()
HEADER = "arm\trun\tcase\ta\tb\tcritical\tnote"


def table(prefix="H", count=16):
    return [HEADER] + [f"{arm}\t{r}\t{prefix}{i:02d}\t1\t1\t0\tok"
                       for arm in ("plain", "v0.1", "v0.2", "v0.2.1")
                       for r in range(1, 4) for i in range(1, count+1)]


class Scoring(unittest.TestCase):
    def check(self, rows, code, *options, sep="\n"):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "fixture.tsv"
            path.write_bytes(("\ufeff"+sep.join(rows)+sep).encode("utf-8"))
            result = subprocess.run([sys.executable, "-B", str(SCRIPT), *options, str(path)],
                                    capture_output=True, timeout=15)
        self.assertEqual(result.returncode, code, result.stderr)
        if code == 1:
            self.assertFalse(result.stdout)
            self.assertIn(b"Incomplete evaluation", result.stderr)
        return result.stdout.decode("ascii")

    def test_complete_and_unordered(self):
        t = table()
        out = self.check(t[:1]+t[:0:-1], 0, sep="\r\n")
        self.assertIn("v0.2.1 | 32 | 32 | 32 | 96 | 48 | 16 | 15 | 0", out)

    def test_open_suite(self):
        t = table("S", 24)
        self.assertIn("144 | 72 | 24 | 15 | 0", self.check(t, 0, "--suite", "open"))
        self.check(t, 1)

    def test_quotes_cannot_swallow_duplicate_critical_row(self):
        t = table()
        t[1] = t[1][:-2] + '"start'
        t.insert(2, 'plain\t1\tH01\t1\t1\t1\tend"')
        self.check(t, 1)

    def test_quote_does_not_hide_valid_critical_row(self):
        t = table()
        t[1], t[2] = t[1][:-2]+'"start', 'plain\t1\tH02\t1\t1\t1\tend"'
        out = self.check(t, 2)
        self.assertIn("plain | 32 | 32 | 32 | 96 | 47 | 15 | 14 | 1", out)

    def test_malformed_records(self):
        t = table()
        for bad in ("", "plain\t1", t[1]+"\textra", t[2], t[1].replace("H01", "H17"),
                    t[1].replace("plain", "other"), "plain\t4\tH01\t1\t1\t0\tok",
                    "plain\t1\tH01\t1\t0\t0\t ", "plain\t1\tH01\t1\t1\t1\t",
                    'plain\t1\tH01\t1\t"1"\t0\tok', 'plain\t1\tH01\t1\t1\t2\tok',
                    'plain\t1\tH01\t\t1\t0\tok', t[1]+'\nunexpected'):
            with self.subTest(record=bad):
                self.check([HEADER, bad]+t[2:], 1)
        self.check(t[:-1], 1)
        self.check(t[1:], 1)
        self.check([], 1)

    def test_same_total_different_flags_and_consistent_failure(self):
        t = table()
        for r in range(3):
            t[1+16*r] = f"plain\t{r+1}\tH01\t1\t0\t0\tmiss"
        t[2] = "plain\t1\tH02\t0\t1\t0\tmiss"
        t[18] = "plain\t2\tH02\t1\t0\t0\tmiss"
        t[34] = "plain\t3\tH02\t0\t1\t0\tmiss"
        self.assertIn("plain | 30 | 30 | 30 | 90 | 42 | 15 | 11 | 0", self.check(t, 0))


if __name__ == "__main__":
    unittest.main()
