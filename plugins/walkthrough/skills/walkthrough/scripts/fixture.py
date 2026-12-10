"""The test repository that the tests of the walkthrough scripts share. Python 3.9, standard library only."""
import json
import os
import stat
import subprocess
from typing import Any, Dict

GIT_OPTIONS = ("-c", "user.name=Fixture", "-c", "user.email=fixture@example.com",
               "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false")
DATE = "2026-01-01T12:00:00 +0000"


def run_git(repo: str, *args: str) -> str:
    """Run git in `repo` with fixed options and dates. Return stdout without the newline at the end."""
    env = dict(os.environ, GIT_AUTHOR_DATE=DATE, GIT_COMMITTER_DATE=DATE,
               GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    run = subprocess.run(["git", *GIT_OPTIONS, "-C", repo, *args], env=env, stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if run.returncode != 0:
        raise subprocess.CalledProcessError(run.returncode, args, run.stdout, run.stderr)
    return run.stdout.decode("utf-8").rstrip("\n")


def _write(repo: str, path: str, data: bytes) -> None:
    full = os.path.join(repo, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "wb") as f:
        f.write(data)


def _read(repo: str, path: str) -> str:
    with open(os.path.join(repo, path), "rb") as f:
        return f.read().decode("utf-8")


def _commit(repo: str, message: str) -> str:
    run_git(repo, "add", "-A")
    run_git(repo, "commit", "--quiet", "-m", message)
    return run_git(repo, "rev-parse", "HEAD")


def _edit_line(repo: str, path: str, number: int, text: str) -> None:
    old = _read(repo, path).split("\n")
    old[number - 1] = text.rstrip("\n")
    _write(repo, path, "\n".join(old).encode("utf-8"))


def make_repo(tmp: str) -> Dict[str, str]:
    """Make the repository of Shared Formats F in `tmp`, with `feature` checked out."""
    repo = os.path.join(tmp, "repo")
    os.makedirs(repo)
    run_git(repo, "init", "--quiet", "-b", "main")
    app = "".join("def f%d():\n    return %d\n\n" % (i, i) for i in range(1, 14)) + "# end\n"
    _write(repo, "app.py", app.encode())
    _write(repo, "page.html", b"<!DOCTYPE html>\n<html>\n<body>\n<p>Hello</p>\n</body>\n</html>\n")
    _write(repo, "notes.txt", b"one\ntwo two\x0c\tthree")
    _write(repo, "win.txt", b"a\r\nb\r\nc\r\n")
    _write(repo, "logo.png", b"\x89PNG\r\n\x1a\n" + bytes(8))
    _write(repo, "old.txt", b"x\ny\nz\n")
    _write(repo, "run.sh", b"echo hi\n")
    base = _commit(repo, "Base files")

    run_git(repo, "checkout", "--quiet", "-b", "feature")
    _edit_line(repo, "app.py", 2, "    return 100")
    app1 = _read(repo, "app.py").replace("# end\n", "def extra():\n    return 0\n\n# end\n")
    _write(repo, "app.py", app1.encode())
    c1 = _commit(repo, "Change app.py in two places\n\nf1 returns 100, and a new function extra() returns 0.")

    tests = "".join("def test_%d(): assert f(1) == %d\n" % (i, i) for i in range(1, 61))
    _write(repo, "test_app.py", tests.encode())
    page = _read(repo, "page.html").replace("<p>Hello</p>\n", '<p>Hello</p>\n<script>alert("x")</script></script><!--\n')
    _write(repo, "page.html", page.encode())
    c2 = _commit(repo, "Add a big test file and a script tag")

    _write(repo, "logo.png", b"\x89PNG\r\n\x1a\n" + bytes(12))
    _write(repo, "notes.txt", b"one\nTWO two\x0c\tthree")
    _write(repo, "win.txt", b"a\r\nB\r\nc\r\n")
    os.remove(os.path.join(repo, "old.txt"))
    _write(repo, "package-lock.json", b'{"lockfileVersion": 3}\n')
    _write(repo, "docs/read me.md", b"# Read me\n")
    _write(repo, "docs/café.md", "# Café\n".encode("utf-8"))
    _write(repo, "empty.txt", b"")
    _edit_line(repo, "page.html", 2, '<html lang="en">')
    os.chmod(os.path.join(repo, "run.sh"), 0o755 | stat.S_IRUSR)
    run_git(repo, "add", "-A")
    run_git(repo, "update-index", "--chmod=+x", "run.sh")
    c3 = _commit(repo, "Change the logo, the notes, and other files")

    run_git(repo, "checkout", "--quiet", "main")
    _edit_line(repo, "app.py", 20, "    return 70")
    main = _commit(repo, "Change f7 on main")

    run_git(repo, "checkout", "--quiet", "feature")
    run_git(repo, "merge", "--quiet", "--no-ff", "main", "-m", "Merge main into feature")
    merge = run_git(repo, "rev-parse", "HEAD")
    _edit_line(repo, "app.py", 38, "    return 130")
    c4 = _commit(repo, "Change app.py after the merge")
    return {"repo": repo, "base": base, "main": main, "c1": c1, "c2": c2, "c3": c3, "merge": merge, "c4": c4}


def fake_gh(tmp: str, payload: Any) -> str:
    """Write an executable `gh` that prints `payload` as JSON into a new folder. Return the folder."""
    folder = os.path.join(tmp, "fake-gh-%d" % len(os.listdir(tmp)))
    os.makedirs(folder)
    data = os.path.join(folder, "payload.json")
    with open(data, "w", encoding="utf-8") as f:
        json.dump(payload, f)
    script = os.path.join(folder, "gh")
    with open(script, "w", encoding="utf-8") as f:
        f.write("#!/bin/sh\ncat '%s'\n" % data.replace("'", "'\\''"))
    os.chmod(script, 0o755)
    return folder
