"""Shared subprocess and checkout helpers for the pinned W3C suites."""

import subprocess


def command(*args):
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", timeout=30)


def checkout(path, workspace, url, revision, directory="tests"):
    if path is None:
        path = workspace / "suite"
        path.mkdir()
        subprocess.run(["git", "-C", path, "init", "--quiet"], check=True)
        subprocess.run(
            ["git", "-C", path, "fetch", "--quiet", "--depth", "1", url, revision],
            check=True,
        )
        subprocess.run(["git", "-C", path, "checkout", "--quiet", "--detach", "FETCH_HEAD"], check=True)
    actual = command("git", "-C", path, "rev-parse", "HEAD").stdout.strip()
    if actual != revision:
        raise ValueError(f"{path} must be checked out at {revision}")
    changes = command("git", "-C", path, "status", "--porcelain", "--untracked-files=no", "--", directory)
    if changes.returncode != 0 or changes.stdout:
        raise ValueError(f"{path}/{directory} has changes")
    return path / directory
