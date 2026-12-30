"""Screen the Git index locally. Diagnostics deliberately omit names and content."""
import os
from pathlib import Path, PurePosixPath
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
REDIRECTS = ("GIT_DIR", "GIT_COMMON_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
             "GIT_OBJECT_DIRECTORY")
SPECIAL = {"LICENSE", ".gitignore", ".gitattributes"}
SUFFIXES = {".md", ".py", ".json", ".tsv", ".yml", ".yaml"}
PRIVATE = re.compile(
    r"(?:^|[/_.-])(?:private|local|build|env|secrets?|credentials?|raw|logs?|dumps?|"
    r"snapshots?|transcripts?|answers?|outputs?|personal|sessions?|zip|tar|gz|7z|rar)(?:$|[/_.-])", re.I
)
RULES = {
    "HOME": re.compile(r"(?:[a-z]:[\\/]+(?:users|documents and settings)[\\/]+"
                       r"|/(?:home|users|root)/)\S+", re.I),
    "EMAIL": re.compile(r"[\w.+%'-]{1,64}@[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}", re.I),
    "KEY": re.compile(
        r"-----BEGIN (?:[\w-]+ )?PRIVATE KEY-----"
        r"|(?:gh[pousr]_|github_pat_|sk-|glpat-|xox[baprs]-)[\w-]{16,}"
        r"|(?:AKIA|ASIA)[A-Z0-9]{16}|AIza[\w-]{30,}"
        r"""|(?i:\b(?:api[_-]?key|(?:access[_-]?)?token|(?:client[_-]?)?secret|password)"""
        r"""["']?\s*[:=]\s*["']?[\w./+=-]{8,}|bearer\s+[\w./+=-]{12,})"""
    ),
}


def git(*args):
    return subprocess.check_output(
        ["git", "--no-replace-objects", *args], cwd=ROOT, stderr=subprocess.DEVNULL,
        env={**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": ""},
    )


def findings(record):
    header, raw_name = record.split(b"\t", 1)
    mode, oid, stage = header.split()
    if stage != b"0" or mode != b"100644":
        yield "MODE_OR_CONFLICT", 0
        return
    name = raw_name.decode()
    if name not in SPECIAL and PurePosixPath(name).suffix.lower() not in SUFFIXES:
        yield "TYPE", 0
    if PRIVATE.search(name) or "\\" in name or not name.isprintable():
        yield "PRIVATE_PATH", 0
    for code, pattern in RULES.items():
        if pattern.search(name):
            yield code, 0
    content = git("cat-file", "blob", oid.decode())
    if b"\0" in content or content.startswith(b"version https://git-lfs.github.com/spec/"):
        yield "BINARY_OR_POINTER", 0
        return
    text = "\n".join(content.decode().splitlines())
    for code, pattern in RULES.items():
        match = pattern.search(text)
        if match:
            yield code, 1 + text.count("\n", 0, match.start())


def main():
    errors = (OSError, subprocess.SubprocessError, ValueError)
    try:
        # Worktrees have a .git file. A source ZIP inside another repo has neither.
        if not (ROOT / ".git").exists() or any(k in os.environ for k in REDIRECTS):
            raise ValueError
        index = git("ls-files", "--stage", "-z", "--", ":/")
        if not index.endswith(b"\0"):
            raise ValueError
    except errors:
        print("INCOMPLETE file=0")
        return 2
    status = 0
    for number, record in enumerate(index[:-1].split(b"\0"), 1):
        try:
            for rule, line in findings(record):
                print(f"{rule} file={number} line={line}")
                status = max(status, 1)
        except errors:
            print(f"INCOMPLETE file={number}")
            status = 2
    if status == 0:
        print(f"OK files={number}")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
