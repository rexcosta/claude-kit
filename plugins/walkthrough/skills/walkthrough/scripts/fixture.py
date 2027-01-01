"""The test repository that the tests of the walkthrough scripts share. Python 3.9, standard library only."""
import json
import os
import stat
import subprocess
from typing import Any, Dict, Optional, Tuple

# Without maintenance.auto=false, each commit starts `git maintenance run --auto` in the background. In a repository
# with many files, that program can write into .git while a test removes the repository, and the removal fails.
GIT_OPTIONS = ("-c", "user.name=Fixture", "-c", "user.email=fixture@example.com",
               "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false", "-c", "maintenance.auto=false")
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
    """Make the test repository in `tmp`, with `feature` checked out."""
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


# The files that `add_renames` gives a new path: the old path, then the new path
RENAMED = (("lib/old name.py", "src/new name.py"), ("same.txt", "moved.txt"), ("tool.sh", "start.sh"),
           ("pic.bin", "pic2.bin"), ("café.md", "thé.md"))


def add_rename_base(repo: str) -> str:
    """Commit, on the branch that is checked out, the files that `add_renames` gives a new path, and keep.txt.
    Return the commit."""
    _write(repo, "lib/old name.py", "".join("def g%d():\n    return %d\n\n" % (i, i) for i in range(1, 30)).encode())
    _write(repo, "same.txt", b"one\ntwo\nthree\nfour\nfive\nsix\n")
    _write(repo, "tool.sh", b"#!/bin/sh\necho one\necho two\necho three\n")
    _write(repo, "pic.bin", bytes(range(256)) * 4)
    _write(repo, "café.md", ("# Café\n\n" + "".join("line %d\n" % i for i in range(1, 41))).encode("utf-8"))
    _write(repo, "keep.txt", "".join("row %d\n" % i for i in range(1, 31)).encode())
    return _commit(repo, "Add files for the renames")


def add_renames(repo: str) -> str:
    """Commit a new path for each file of RENAMED. `lib/old name.py` and `café.md` also change one line, and
    `tool.sh` also gets the mode 100755. The two other files keep their content. `copy.txt` is a copy of keep.txt,
    which stays. Return the commit."""
    for old, new in RENAMED:
        with open(os.path.join(repo, old), "rb") as f:
            data = f.read()
        os.remove(os.path.join(repo, old))
        _write(repo, new, data)
    _edit_line(repo, "src/new name.py", 20, "    return 70")
    _edit_line(repo, "thé.md", 7, "LINE 5")
    _write(repo, "copy.txt", _read(repo, "keep.txt").encode())
    os.chmod(os.path.join(repo, "start.sh"), 0o755 | stat.S_IRUSR)
    run_git(repo, "add", "-A")
    run_git(repo, "update-index", "--chmod=+x", "start.sh")
    return _commit(repo, "Give a new path to five files")


def add_half_changed(repo: str) -> Tuple[str, str]:
    """Commit two files of 40 lines, where all the lines of a file have the same length. Then commit a new path for
    each of them, with different lines: most.txt becomes most2.txt with 19 different lines (52% of its text stays),
    and least.txt becomes least2.txt with 21 different lines (47% stays). Return the two commits."""
    for name, word in (("most.txt", "first"), ("least.txt", "other")):
        _write(repo, name, "".join("%s text, line %02d\n" % (word, i) for i in range(1, 41)).encode())
    before = _commit(repo, "Add two files of 40 lines")
    for name, different in (("most.txt", 19), ("least.txt", 21)):
        text = _read(repo, name).split("\n")
        text[:different] = [line.upper() for line in text[:different]]
        os.remove(os.path.join(repo, name))
        _write(repo, name.replace(".txt", "2.txt"), "\n".join(text).encode())
    return before, _commit(repo, "Give a new path to two files with many different lines")


def add_many_renames(repo: str, count: int, same: int = 2) -> Tuple[str, str, str]:
    """Commit `same` + `count` + 1 files in the folder `many`. Then commit a new path, in the folder `more` and with
    a different name, for each file but the last one: the first `same` files keep their text, and each other file
    gets one different line. Then commit the same for the last file. Return the three commits. Thus, from the first
    commit, the second commit has `count` files with a new path and a different text, and the third one has
    `count` + 1 such files."""
    total = same + count + 1
    for i in range(total):
        _write(repo, "many/f%04d.txt" % i, "".join("file %d, line %d\n" % (i, k) for k in range(1, 9)).encode())
    commits = [_commit(repo, "Add %d files" % total)]
    for last in (range(total - 1), range(total - 1, total)):
        for i in last:
            text = _read(repo, "many/f%04d.txt" % i)
            os.remove(os.path.join(repo, "many/f%04d.txt" % i))
            _write(repo, "more/g%04d.txt" % i, (text if i < same else text.replace("line 3\n", "LINE 3\n")).encode())
        commits.append(_commit(repo, "Give a new path to %d file%s" % (len(last), "" if len(last) == 1 else "s")))
    return commits[0], commits[1], commits[2]


def add_moved_links(repo: str) -> Tuple[str, str]:
    """Commit a link, a submodule, and plain.txt. Then commit a new path for the link and for the submodule, and a
    link at the path of plain.txt (a change of the type of the file). Return the two commits. The submodule is only
    an entry in the tree, with no `.gitmodules` file and no folder: `git add -A` would remove it."""
    module = run_git(repo, "rev-parse", "HEAD")
    os.symlink("app.py", os.path.join(repo, "link"))
    _write(repo, "plain.txt", b"plain\n")
    run_git(repo, "add", "-A")
    run_git(repo, "update-index", "--add", "--cacheinfo", "160000,%s,module" % module)
    run_git(repo, "commit", "--quiet", "-m", "Add a link, a submodule, and a file")
    before = run_git(repo, "rev-parse", "HEAD")
    os.makedirs(os.path.join(repo, "links"))
    os.rename(os.path.join(repo, "link"), os.path.join(repo, "links", "link2"))
    os.remove(os.path.join(repo, "plain.txt"))
    os.symlink("run.sh", os.path.join(repo, "plain.txt"))
    run_git(repo, "add", "-A")
    run_git(repo, "update-index", "--force-remove", "module")
    run_git(repo, "update-index", "--add", "--cacheinfo", "160000,%s,modules/module2" % module)
    run_git(repo, "commit", "--quiet", "-m", "Give a new path to a link and to a submodule")
    return before, run_git(repo, "rev-parse", "HEAD")


# The files of `add_generated` that have ten lines in its first commit, and one different line in its second commit
GENERATED_FILES = ("app.min.js", "sp ace.min.js", "café.min.js", "first.min.js", "vendor/lib.py", "kept/yarn.lock",
                   "yarn.lock", "x.odd", "gen/data.py", "own.py")


def add_generated(repo: str) -> Tuple[str, str]:
    """Commit two `.gitattributes` files that tell which files are generated files, and the files of
    GENERATED_FILES. Then commit one different line in each of these files and in package-lock.json, a new path for
    first.min.js, the new file new.min.js, and a line in `.gitattributes` that gives own.py as a generated file.
    Return the two commits."""
    _write(repo, ".gitattributes", b"*.min.js linguist-generated\n"
                                   b"package-lock.json -linguist-generated\n"
                                   b"vendor/** linguist-generated=true\n"
                                   b"kept/*.lock linguist-generated=false\n"
                                   b"*.odd linguist-generated=yes\n")
    _write(repo, "gen/.gitattributes", b"data.py linguist-generated\n")
    for path in GENERATED_FILES:
        _write(repo, path, "".join("%s, line %d\n" % (path, i) for i in range(1, 11)).encode("utf-8"))
    before = _commit(repo, "Add the attributes and their files")
    for path in GENERATED_FILES + ("package-lock.json",):
        _edit_line(repo, path, 1, "a different line")
    os.rename(os.path.join(repo, "first.min.js"), os.path.join(repo, "second.min.js"))
    _write(repo, "new.min.js", b"new\n")
    _write(repo, ".gitattributes", (_read(repo, ".gitattributes") + "own.py linguist-generated\n").encode("utf-8"))
    return before, _commit(repo, "Change the files of the attributes")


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


def failing_gh(tmp: str, message: str = "error connecting to api.github.com") -> str:
    """Write an executable `gh` that prints `message` as an error, and stops with exit code 1, into a new folder.
    Return the folder. Thus `gh` is as it is offline, or when the user is not logged in."""
    folder = os.path.join(tmp, "fake-gh-%d" % len(os.listdir(tmp)))
    os.makedirs(folder)
    script = os.path.join(folder, "gh")
    with open(script, "w", encoding="utf-8") as f:
        f.write("#!/bin/sh\necho '%s' >&2\nexit 1\n" % message.replace("'", "'\\''"))
    os.chmod(script, 0o755)
    return folder


def cut(review: Dict[str, Any]) -> None:
    """Write the steps of the test review into `review` (made by `start` on the fixture)."""
    plan = {
        "c1": [("app.py", ["p1"]), ("app.py", ["p2"])],
        "c2": [("test_app.py", ["p1:1-30"]), ("test_app.py", ["p1:31-60"]), ("page.html", ["p1"])],
        "c3": [(path, ["p1"]) for path in ("docs/café.md", "docs/read me.md", "empty.txt", "logo.png", "notes.txt",
                                          "old.txt", "package-lock.json", "page.html", "run.sh", "win.txt")],
        "c4": [("app.py", ["p1"])],
    }
    for section in review["sections"]:
        steps = plan[section["id"]]
        section["steps"] = [{"id": "%s.s%d" % (section["id"], n), "file": path, "parts": parts,
                             "text": "Step %s.s%d." % (section["id"], n)}
                            for n, (path, parts) in enumerate(steps, 1)]
        section["next"] = len(steps) + 1


def make_review(tmp: str, shas: Optional[Dict[str, str]] = None) -> Tuple[Dict[str, str], str]:
    """Make the fixture repository (or use `shas`), start a review named "fixture", cut and save it.
    Return the shas and the folder."""
    import review_file
    shas = shas or make_repo(tmp)
    folder = review_file.start(shas["repo"], branch="feature", name="fixture")
    review = review_file.load(folder)
    cut(review)
    review_file.save(folder, review)
    return shas, folder


def make_page(tmp: str) -> Tuple[Dict[str, str], str, str]:
    """`make_review`, then `build`. Return the shas, the folder, and the path of review.html."""
    import review_page
    shas, folder = make_review(tmp)
    page, _ = review_page.build(folder)
    return shas, folder, page


def _one_step_for_each_file(folder: str, repo: str) -> None:
    """Add the new commits of the branch to the review of `make_review`. Each file of their sections is one step,
    in the sequence of the sorted paths."""
    import review_file
    review = review_file.load(folder)
    review_file.update(review, repo)
    files = review_file.section_files(review, repo)
    for section in review["sections"][4:]:
        paths = sorted(files[section["id"]])
        section["steps"] = [{"id": "%s.s%d" % (section["id"], n), "file": path, "parts": ["p1"],
                             "text": "Step %s.s%d." % (section["id"], n)} for n, path in enumerate(paths, 1)]
        section["next"] = len(paths) + 1
    review_file.save(folder, review)


def make_rename_review(tmp: str) -> Tuple[Dict[str, str], str]:
    """`make_review`, then three commits on `feature`, and their sections with steps: c5 adds the files of
    `add_rename_base`, c6 gives them a new path (`add_renames`), and c7 changes line 2 of `src/new name.py`.
    Each file of these sections is one step, in the sequence of the sorted paths: in c6, copy.txt is c6.s1,
    moved.txt c6.s2, pic2.bin c6.s3, `src/new name.py` c6.s4, start.sh c6.s5, and thé.md c6.s6.
    Return the shas (with c5, c6, and c7) and the folder."""
    shas, folder = make_review(tmp)
    repo = shas["repo"]
    shas = dict(shas, c5=add_rename_base(repo), c6=add_renames(repo))
    _edit_line(repo, "src/new name.py", 2, "    return 10")
    shas["c7"] = _commit(repo, "Change g1 after the new path")
    _one_step_for_each_file(folder, repo)
    return shas, folder


def make_rename_page(tmp: str) -> Tuple[Dict[str, str], str, str]:
    """`make_rename_review`, then `build`. Return the shas, the folder, and the path of review.html."""
    import review_page
    shas, folder = make_rename_review(tmp)
    page, _ = review_page.build(folder)
    return shas, folder, page


def make_path_history_page(tmp: str) -> Tuple[Dict[str, str], str, str]:
    """`make_review`, then nine commits on `feature`, and the page. c5 adds first.py, gone.py, and other.py. Then
    first.py changes (c6), gets the path `lib/second.py` (c7), changes (c8), gets its first path again (c9), and
    changes (c10). c11 removes gone.py, c12 gives its path to other.py, and c13 changes the file. A commit that gives
    a file a new path also changes one line of the file. Each file of these sections is one step.
    Return the shas (with c5 to c13), the folder, and the path of review.html."""
    import review_page
    shas, folder = make_review(tmp)
    repo = shas["repo"]

    def move(old: str, new: str, number: int, text: str) -> None:
        _write(repo, new, _read(repo, old).encode())
        os.remove(os.path.join(repo, old))
        _edit_line(repo, new, number, text)

    for name in ("first", "gone", "other"):
        _write(repo, name + ".py", "".join("def %s%d():\n    return %d\n\n" % (name, i, i) for i in range(1, 21)).encode())
    shas = dict(shas, c5=_commit(repo, "Add three files"))
    _edit_line(repo, "first.py", 2, "    return 100")
    shas["c6"] = _commit(repo, "Change first.py")
    move("first.py", "lib/second.py", 5, "    return 200")
    shas["c7"] = _commit(repo, "Give first.py a new path")
    _edit_line(repo, "lib/second.py", 8, "    return 300")
    shas["c8"] = _commit(repo, "Change the file at its new path")
    move("lib/second.py", "first.py", 11, "    return 400")
    shas["c9"] = _commit(repo, "Give the file its first path again")
    _edit_line(repo, "first.py", 14, "    return 500")
    shas["c10"] = _commit(repo, "Change first.py again")
    os.remove(os.path.join(repo, "gone.py"))
    shas["c11"] = _commit(repo, "Remove gone.py")
    move("other.py", "gone.py", 2, "    return 600")
    shas["c12"] = _commit(repo, "Give other.py the path of the removed file")
    _edit_line(repo, "gone.py", 5, "    return 700")
    shas["c13"] = _commit(repo, "Change gone.py")
    _one_step_for_each_file(folder, repo)
    return shas, folder, review_page.build(folder)[0]


# The paths of two files before and after `make_long_path_page`, as long as the paths of a Java project and of this
# plugin. In the row of each file, the path with `renamed from` and the old path is wider than the code panel.
LONG_RENAMED = ("app/src/main/java/com/example/billing/internal/legacy/InvoiceLineItemTaxCalculatorServiceImpl.java",
                "app/src/main/java/com/example/billing/tax/InvoiceLineItemTaxCalculator.java")
LONG_MOVED = ("plugins/walkthrough/skills/walkthrough/references/review-file.md",
              "plugins/walkthrough/skills/walkthrough/docs/review-file.md")


def make_long_path_page(tmp: str) -> str:
    """`make_review`, then two commits on `feature`, and the page: c5 adds three files, and c6 gives them new paths.
    The file of LONG_RENAMED and a.txt (which becomes b.txt) also change one line. The file of LONG_MOVED keeps its
    content. Return the path of review.html."""
    import review_page
    shas, folder = make_review(tmp)
    repo = shas["repo"]
    # Each file has its own word: git must not find the text of one file at the old path of a different file
    renamed = ((LONG_RENAMED, "line", True), (("a.txt", "b.txt"), "row", True), (LONG_MOVED, "note", False))
    for (old, _), word, _ in renamed:
        _write(repo, old, "".join("%s %d\n" % (word, i) for i in range(1, 41)).encode())
    _commit(repo, "Add three files")
    for (old, new), word, changes in renamed:
        _write(repo, new, _read(repo, old).encode())
        os.remove(os.path.join(repo, old))
        if changes:
            _edit_line(repo, new, 5, word.upper() + " 5")
    _commit(repo, "Give a new path to three files")
    _one_step_for_each_file(folder, repo)
    return review_page.build(folder)[0]


def make_three_changes_page(tmp: str) -> str:
    """Make the test repository, and a commit that changes three lines of app.py that are far from each other. Build
    the page of a review of that commit, with the three parts in one step. Return the path of review.html."""
    import review_file
    import review_page
    repo = make_repo(tmp)["repo"]
    before = run_git(repo, "rev-parse", "HEAD")
    for number in (5, 20, 35):
        _edit_line(repo, "app.py", number, "    return 0")
    _commit(repo, "Change three functions")
    folder = review_file.start(repo, branch="feature", base=before, name="three-changes")
    review = review_file.load(folder)
    review["sections"][0].update(next=2, steps=[{"id": "c1.s1", "file": "app.py", "parts": ["p1", "p2", "p3"],
                                                 "text": "Three functions return 0."}])
    review_file.save(folder, review)
    return review_page.build(folder)[0]


def marks(review: Dict[str, Any], *lines: str) -> str:
    """The text of the marks for the version of `review`, as the page of that version gives it: the first line with
    the build of the page and the check value of `lines`, and then `lines`."""
    import review_answers
    version = review["version"]
    return "walkthrough-answers %s branch v%d %s %s\n%s" % (
        review["name"], version, review["pages"][str(version)]["build"], review_answers.check_value(lines),
        "".join(line + "\n" for line in lines))


def with_options(folder: str) -> str:
    """Record the answers of version 1 of the fixture page, write the entries of Claude for version 2, and build
    version 2. Return the path of review.html."""
    import review_answers
    import review_file
    import review_page
    review = review_file.load(folder)
    text = marks(review, "no branch Use a better name.", "no c1.s1 Why 100?", "no c1 Name the two changes.")
    review_answers.record(review, review_answers.parse(text), text)
    entries = {
        "c1.s1": {"version": 2, "reply": "The tests need a large value.", "options": [
            {"text": "Return 1000.", "steps": [
                {"file": "app.py", "text": "Make f1 return 1000.",
                 "edits": [{"old": "    return 100\n", "new": "    return 1000\n"}]}]},
            {"text": "Add a constant.", "steps": [
                {"file": "app.py", "text": "Add ONE.", "edits": [{"old": "def f1():\n", "new": "ONE = 100\n\n\ndef f1():\n"}]},
                {"file": "app.py", "text": "Use ONE.", "edits": [{"old": "    return 100\n", "new": "    return ONE\n"}]}]}]},
        "c1": {"version": 2, "options": [{"text": "Change f1 and add extra()\n\nf1 returns 100. extra() returns 0."},
                                         {"text": "Update app.py"}]},
        "branch": {"version": 2, "options": [{"text": "f1-and-extra"}, {"text": "app-changes"}]},
    }
    for item_id, entry in entries.items():
        review["items"][item_id]["thread"].append(entry)
    review_file.save(folder, review)
    return review_page.build(folder)[0]
