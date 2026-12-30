"""Build from a local Git commit. No network calls, tag creation or publication."""
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SKILL = "ishikawa-analysis"
FILES = ("SKILL.md", "references/model.md", "references/example.md")


def git(*args):
    return subprocess.check_output(["git", "--no-replace-objects", *args], cwd=ROOT)


def payloads(meta, commit):
    version = meta["version"]
    if not re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", version, re.ASCII):
        raise ValueError("Expected a version such as 0.2.1")
    if not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", commit):
        raise ValueError("Expected a full commit identifier")
    tag = "v" + version
    if meta["name"] != f"{SKILL} {tag}" or not meta["body"].strip():
        raise ValueError("Check release name, version and notes")
    return {
        "tag.json": {"ref": "refs/tags/" + tag, "sha": commit},
        "release.json": {
            "tag_name": tag, "target_commitish": commit,
            "name": meta["name"], "body": meta["body"],
            "draft": True, "prerelease": True, "generate_release_notes": False,
        },
    }


def package(commit, version):
    prefix = f"skills/{SKILL}/"
    entries = git("ls-tree", "-rz", commit, "--", prefix).split(b"\0")
    paths = {}
    for entry in filter(None, entries):
        fields, path = entry.split(b"\t", 1)
        mode, kind, oid = fields.split()
        if mode != b"100644" or kind != b"blob":
            raise ValueError("Only regular non-executable files are allowed")
        paths[path.decode()] = oid.decode()
    if set(paths) != {prefix + name for name in FILES}:
        raise ValueError("Unexpected skill file list")
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        for name in FILES:
            content = git("cat-file", "blob", paths[prefix + name])
            if name == "SKILL.md" and f"Методика {version}. " not in content.decode():
                raise ValueError("SKILL.md version differs from release metadata")
            info = zipfile.ZipInfo(f"{SKILL}/{name}", (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, content, compress_type=zipfile.ZIP_DEFLATED)
    return data.getvalue()


def main():
    commit = git("rev-parse", "--verify", "HEAD^{commit}").decode().strip()
    meta = json.loads(git("show", f"{commit}:release/metadata.json"))
    bodies = payloads(meta, commit)
    products = {n: (json.dumps(v, ensure_ascii=False, indent=2) + "\n").encode()
                for n, v in bodies.items()}
    products[SKILL + ".zip"] = package(commit, meta["version"])
    products["SHA256SUMS"] = "".join(
        f"{hashlib.sha256(data).hexdigest()}  {name}\n"
        for name, data in sorted(products.items())
    ).encode()
    folder = ROOT
    for part in ("build", "v" + meta["version"], commit):
        folder = folder / part
        if folder.is_symlink() or folder.resolve() != folder:
            raise ValueError("Build directory must not be redirected")
        folder.mkdir(exist_ok=True)
    for name, data in products.items():
        path = folder / name
        if path.is_symlink() or (path.exists() and path.read_bytes() != data):
            raise FileExistsError(f"Refusing to replace {name}")
        if not path.exists():
            with path.open("xb") as out:
                out.write(data)
    print(folder.relative_to(ROOT).as_posix())


if __name__ == "__main__":
    main()
