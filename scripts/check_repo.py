"""Check source, tracked history and the optional submission remote."""
import argparse
import os
import re
import subprocess
from pathlib import Path

LIMIT = 10_000_000
DENY_DIRS = {".venv", ".data", "node_modules", "dist", "__pycache__", "coverage", "playwright-report", "test-results"}
DENY_SUFFIXES = {".pem", ".key", ".pfx", ".exe", ".dll", ".zip", ".whl", ".db", ".session-secret", ".wav", ".mp4"}
KEYS = [
    re.compile(rb"AIza[0-9A-Za-z_-]{35}"),
    re.compile(rb"gh[pousr]_[0-9A-Za-z]{30,}"),
    re.compile(rb"-----BEGIN (?:[A-Z0-9]+ )?PRIVATE KEY-----"),
    re.compile(rb"(?m)^(?:SESSION_SECRET|GEMINI_API_KEY)=[A-Za-z0-9_-]{16,}"),
]


def git(*args: str, allowed_failure: bool = False) -> bytes:
    value = subprocess.run(["git", *args], capture_output=True, check=not allowed_failure)
    return value.stdout


def inspect(name: str, contents: bytes) -> list[str]:
    relative = Path(name)
    filename = relative.name.lower()
    failures = []
    if (DENY_DIRS & set(relative.parts) or relative.suffix.lower() in DENY_SUFFIXES
        or ("credentials" in filename and filename.endswith(".json"))
        or (filename.startswith(".env") and filename != ".env.example")):
        failures.append(f"Excluded path: {name}")
    if any(pattern.search(contents) for pattern in KEYS):
        failures.append(f"Possible secret in {name}")
    if b"\x00" in contents and filename != "flood-exercise.jpg":
        failures.append(f"Unexpected binary: {name}")
    return failures


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--remote", action="store_true", help="Verify exactly one remote branch named main")
    args = parser.parse_args()
    git("rev-parse", "--is-inside-work-tree")
    names = {part.decode() for part in git("ls-files", "--cached", "--others", "--exclude-standard", "-z").split(b"\0") if part}
    object_path = Path(git("rev-parse", "--git-path", "objects").decode().strip())
    git_bytes = sum(file.stat().st_size for file in object_path.rglob("*") if file.is_file())
    room = []
    failures = []
    for name in sorted(names):
        path = Path(name)
        if path.is_file():
            value = path.read_bytes()
            room.append((len(value), name))
            failures.extend(inspect(name, value))
    total = sum(length for length, _ in room)
    staged = git("ls-files", "--stage", "-z")
    for line in staged.split(b"\0"):
        if line:
            fields, name = line.split(b"\t", 1)
            object_id = fields.split()[1].decode()
            failures.extend(inspect(name.decode(), git("cat-file", "blob", object_id)))
    history = git("rev-list", "--all", "--objects", allowed_failure=True).splitlines()
    for entry in history:
        identifier, _, path = entry.partition(b" ")
        if path and git("cat-file", "-t", identifier.decode()).strip() == b"blob":
            failures.extend(inspect(path.decode(), git("cat-file", "blob", identifier.decode())))
    print(f"Source files: {len(room)} | source bytes: {total:,} | Git object bytes: {git_bytes:,}")
    for size, name in sorted(room, reverse=True)[:5]:
        print(f"{size:>9,}  {name}")
    print(git("status", "--short", "--branch").decode().rstrip())
    if max(total, git_bytes) >= LIMIT:
        failures.append("Repository exceeds the 10 MB source or local Git object limit.")
    ci_base = os.environ.get("GITHUB_BASE_REF") if os.environ.get("GITHUB_ACTIONS") == "true" else None
    if git("branch", "--show-current").strip() != b"main" and ci_base != "main":
        failures.append("The current branch must be main.")
    if args.remote:
        branches = git("ls-remote", "--heads", "origin").decode().splitlines()
        if len(branches) != 1 or not branches[0].endswith("\trefs/heads/main"):
            failures.append("The remote must expose exactly one branch, main.")
        else:
            print("Remote branches: 1 (main).")
    else:
        print("Remote branch verification was not requested.")
    if failures:
        raise SystemExit("\n".join(sorted(set(failures))))
    print("Source, index and available Git history checks passed.")


if __name__ == "__main__":
    main()
