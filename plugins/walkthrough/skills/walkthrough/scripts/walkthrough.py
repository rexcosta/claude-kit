#!/usr/bin/env python3
"""walkthrough: turn the commits of a git branch into a step-by-step review page.

Run it as `python3 -I walkthrough.py <command>`. Python 3.9, standard library only.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import argparse  # noqa: E402
from typing import Callable, Dict, List, Optional  # noqa: E402

import review_answers  # noqa: E402
import review_apply  # noqa: E402
import review_file  # noqa: E402
import review_page  # noqa: E402
from review_answers import AnswersError  # noqa: E402
from review_file import ReviewError  # noqa: E402
from review_git import GitError  # noqa: E402


def cmd_start(args: argparse.Namespace) -> int:
    if (args.branch is None) == (args.pr is None):
        raise ReviewError("Give a branch or --pr, not both.")
    print(review_file.start(os.getcwd(), branch=args.branch, pr=args.pr, base=args.base, name=args.name))
    return 0


def cmd_parts(args: argparse.Namespace) -> int:
    folder = os.path.abspath(args.folder)
    review = review_file.load(folder)
    repo = review_file.repo_of(folder)
    files = review_file.section_files(review, repo)
    sys.stdout.write(review_file.parts_listing(review, files, review_file.section_commits(review, repo), args.ids))
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    folder = os.path.abspath(args.folder)
    review = review_file.load(folder)
    repo = review_file.repo_of(folder)
    errors, warnings = review_file.check(review, review_file.section_files(review, repo), repo)
    for line in errors:
        print("error: " + line)
    for line in warnings:
        print("warning: " + line)
    print("%s, %s" % (count(len(errors), "error"), count(len(warnings), "warning")))
    return 1 if errors else 0


def count(n: int, word: str) -> str:
    """The number and the word, singular for 1: 1 warning, 2 warnings."""
    return "%d %s%s" % (n, word, "" if n == 1 else "s")


def cmd_update(args: argparse.Namespace) -> int:
    folder = os.path.abspath(args.folder)
    review = review_file.load(folder)
    lines = review_file.update(review, review_file.repo_of(folder))
    review_file.save(folder, review)
    for line in lines:
        print(line)
    return 0


def cmd_apply(args: argparse.Namespace) -> int:
    folder = os.path.abspath(args.folder)
    review = review_file.load(folder)
    paths = review_apply.apply_pick(review, review_file.repo_of(folder), args.id)
    review_file.save(folder, review)
    print("Wrote option %d of %s into: %s. Commit these files, then run update."
          % (review["items"][args.id]["applied"]["option"], args.id, ", ".join(paths)))
    return 0


def cmd_reword(args: argparse.Namespace) -> int:
    folder = os.path.abspath(args.folder)
    review = review_file.load(folder)
    lines = review_apply.reword(review, review_file.repo_of(folder))
    review_file.save(folder, review)
    for line in lines:
        print(line)
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    warnings = []  # type: List[str]
    path, size = review_page.build(os.path.abspath(args.folder), warnings)
    for line in warnings:  # the warnings of the check that build does
        print("warning: " + line)
    print("Wrote %s (%.1f KB)" % (path, size / 1000))
    return 0


def cmd_answers(args: argparse.Namespace) -> int:
    folder = os.path.abspath(args.folder)
    review = review_file.load(folder)
    if args.file == "-":
        text = sys.stdin.read()
    else:
        try:
            with open(args.file, encoding="utf-8", newline="") as f:
                text = f.read()
        except (OSError, ValueError) as e:
            raise ReviewError("Cannot read %s: %s" % (args.file, e))
    lines = review_answers.record(review, review_answers.parse(text), text)
    review_file.save(folder, review)
    for line in lines:
        print(line)
    return 0


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="walkthrough.py", description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", metavar="command")
    commands.required = True

    start = commands.add_parser("start", help="start a review of a branch or a PR; print the folder")
    start.add_argument("branch", nargs="?", help="the branch to review")
    start.add_argument("--pr", type=int, help="the number of a PR, instead of a branch")
    start.add_argument("--base", help="the base revision (an ancestor of the head)")
    start.add_argument("--name", help="the folder name (default: <date>-<branch>)")
    start.set_defaults(run=cmd_start)

    parts = commands.add_parser("parts", help="list the parts of the commits of a review")
    parts.add_argument("folder", help="the review folder")
    parts.add_argument("ids", nargs="*", help="section ids (default: the sections without steps)")
    parts.set_defaults(run=cmd_parts)

    check = commands.add_parser("check", help="check the steps of a review; exit 1 if there are errors")
    check.add_argument("folder", help="the review folder")
    check.set_defaults(run=cmd_check)

    update = commands.add_parser("update", help="add a section for each new commit of the branch")
    update.add_argument("folder", help="the review folder")
    update.set_defaults(run=cmd_update)

    apply = commands.add_parser("apply", help="write the picked option of a step into the worktree of the branch")
    apply.add_argument("folder", help="the review folder")
    apply.add_argument("id", help="the ID of the step item")
    apply.set_defaults(run=cmd_apply)

    reword = commands.add_parser("reword", help="make the picked commit messages and branch name real")
    reword.add_argument("folder", help="the review folder")
    reword.set_defaults(run=cmd_reword)

    build = commands.add_parser("build", help="write review.html for the current version of the review")
    build.add_argument("folder", help="the review folder")
    build.set_defaults(run=cmd_build)

    answers = commands.add_parser("answers", help="read the answers of the page into the review file")
    answers.add_argument("folder", help="the review folder")
    answers.add_argument("file", help="the file with the answers text, or - for standard input")
    answers.set_defaults(run=cmd_answers)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = make_parser().parse_args(argv)
    try:
        return args.run(args)
    except (ReviewError, GitError, AnswersError) as e:
        print("Error: %s" % e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
