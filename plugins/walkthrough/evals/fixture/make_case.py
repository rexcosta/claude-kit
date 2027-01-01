#!/usr/bin/env python3
"""Make the test repository of a test case of the walkthrough plugin, at the state where the case starts.

    python3 -I make_case.py STATE FOLDER [--facts FILE]
    python3 -I make_case.py --check

STATE is one of:
    first-page   the repository with the branch add-rate-limit, and no review
    replies      + a review at version 1 with a page
    picks        + the marks of version 1, and the replies and the alternatives of version 2
    complete     + the marks of version 2, the commit of the picked alternative, and version 3

FOLDER becomes the repository. The `place-files.sh` of each test case gives `.`, because
`claude plugin eval --scaffold` runs it in the folder where Claude works.

--facts FILE writes facts about the case for a grader script: the hashes of the commits, the items of the notes,
the texts of the marks, and the prompt of the case.

--check makes each state in a temporary folder, and makes sure that the prompt.md of its test case is the command of
the skill with the text of the marks of its page. Do it after a change of the scripts: if the hashes of the items
change, each page gets a different build token, and the prompts must get the new tokens.

The review is made with the scripts of the plugin (../../skills/walkthrough/scripts). Every commit has a fixed
author and date, so the hashes, the build tokens, and the prompts are the same each time.
Python 3.9, standard library only."""
import argparse
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "skills", "walkthrough", "scripts"))
sys.path.insert(0, HERE)

import project  # noqa: E402
import review_answers  # noqa: E402
import review_apply  # noqa: E402
import review_file  # noqa: E402
import review_page  # noqa: E402

NAME = "2026-12-11-add-rate-limit"
# The state where each test case starts
CASES = {"walks-through-a-small-branch": "first-page", "replies-to-three-notes": "replies",
         "commits-a-picked-alternative": "picks", "asks-before-reword": "complete"}
STATES = ("first-page", "replies", "picks", "complete")
GIT_OPTIONS = ("-c", "user.name=Test User", "-c", "user.email=test@example.com",
               "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false")
DATE = "2026-12-01T19:00:00 +0000"

# The steps of version 1: (file, parts, text). The cut obeys the rules of the skill.
STEPS = {
    "c1": [
        ("limiter.py", ["p1:1-16"], "Add TokenBucket. It keeps a rate, a capacity, and a clock that the tests can replace. A new bucket is full."),
        ("limiter.py", ["p1:17-22"], "Add _refill(), which adds the tokens for the time since the last call, up to the capacity."),
        ("limiter.py", ["p1:23-30"], "Add take(). It returns False, and takes nothing, when the bucket has too few tokens."),
        ("limiter.py", ["p1:31-37"], "Add wait_time(), the seconds until the bucket has the tokens."),
        ("limiter.py", ["p1:38-40"], "Add per_minute(), which makes a bucket from a number of requests each minute."),
        ("tests/test_limiter.py", ["p1:1-16"], "Start the tests of the limiter with FakeClock, a clock that the tests move by hand."),
        ("tests/test_limiter.py", ["p1:17-40"], "Test take(): a full bucket gives its capacity, fills with time, and does not fill above its capacity."),
        ("tests/test_limiter.py", ["p1:41-56"], "Test wait_time(): no wait with tokens, and the correct wait for one token."),
        ("tests/test_limiter.py", ["p1:57-71"], "Test per_minute(), and the values that TokenBucket refuses."),
    ],
    "c2": [
        ("settings.py", ["p1"], "Add the default limit: 60 requests each minute, and 10 at once."),
        ("client.py", ["p1", "p2", "p3:1-4"], "Import the limiter, and make the bucket of the client from the settings. The tests can replace the sleep."),
        ("client.py", ["p3:5-8"], "Add set_limit(), which replaces the bucket of the client with a new, full bucket."),
        ("client.py", ["p4"], "Make get() wait when the bucket is empty, and then take a token for the request."),
        ("tests/test_client.py", ["p1"], "In the tests, replace the sleep of the client, and set a high limit so that the other tests do not wait."),
        ("tests/test_client.py", ["p2"], "Test the limit: get() does not wait below the limit, and waits one second when the limit is reached."),
        ("README.md", ["p1"], "Add a section about the rate limit to the README."),
    ],
    "c3": [
        ("limiter.py", ["p1"], "Rename wait_time() to delay()."),
        ("tests/test_limiter.py", ["p1", "p2", "p3", "p4"], "Use the new name in the tests of the limiter. The class TestWaitTime becomes TestDelay."),
        ("client.py", ["p1"], "Use the new name in get()."),
        ("README.md", ["p1"], "Use the new name in the README."),
    ],
}

# The items of the three notes of version 1
TAKE = "c1.s3"       # take() returns False
GET = "c2.s4"        # get() waits
NOTES = [
    (TAKE, "Why does take() return False and not raise an error when the bucket is empty?"),
    (GET, "get() sleeps and blocks the caller without a word. Give me options to make that visible or optional."),
    ("c2", "The message does not say that the README has a new section."),
]

# The entries of Claude of version 2
ENTRIES = {
    TAKE: {"reply": "An empty bucket is a usual condition, not an error. get() asks delay() first, and take() tells with False that it took nothing."},
    GET: {"reply": "The two alternatives keep the wait as the default.", "options": [
        {"text": "Write a log line before each wait.", "steps": [
            {"file": "client.py", "text": "Import logging.", "edits": [
                {"old": "import json\nimport time\n", "new": "import json\nimport logging\nimport time\n"}]},
            {"file": "client.py", "text": "Log the seconds before the sleep.", "edits": [
                {"old": "    if wait:\n        _sleep(wait)\n",
                 "new": "    if wait:\n        logging.getLogger(\"client\").info(\"rate limit: waiting %.2f s\", wait)\n        _sleep(wait)\n"}]}]},
        {"text": "Let the caller refuse the wait: get(block=False) raises RateLimited.", "steps": [
            {"file": "client.py", "text": "Add the RateLimited error, and the block parameter of get().", "edits": [
                {"old": "def get(path, params=None):\n    \"\"\"Get a path of the service, and return its JSON data.\"\"\"\n",
                 "new": "class RateLimited(Exception):\n    \"\"\"The limit is reached, and get() must not wait.\"\"\"\n\n\n"
                        "def get(path, params=None, block=True):\n    \"\"\"Get a path of the service, and return its JSON data.\n\n"
                        "    If `block` is False, get() does not wait for the limit: it raises RateLimited.\n    \"\"\"\n"},
                {"old": "    if wait:\n        _sleep(wait)\n",
                 "new": "    if wait and not block:\n        raise RateLimited(\"wait %.2f seconds\" % wait)\n    if wait:\n        _sleep(wait)\n"}]},
            {"file": "tests/test_client.py", "text": "Test that get(block=False) raises and does not sleep.", "edits": [
                {"old": "        self.assertEqual(len(self.urls), 2)\n",
                 "new": "        self.assertEqual(len(self.urls), 2)\n\n"
                        "    def test_get_raises_when_it_must_not_wait(self):\n        client.set_limit(60, burst=1)\n"
                        "        client.get(\"/current\")\n        with self.assertRaises(client.RateLimited):\n"
                        "            client.get(\"/current\", block=False)\n        self.assertEqual(self.sleeps, [])\n"}]}]}]},
    "c2": {"options": [
        {"text": "Limit the requests of the client\n\nget() takes a token for each request, and waits when the bucket is empty.\nThe README has a new section about the limit."},
        {"text": "Add a rate limit to the client, and document it in the README"}]},
}
PICK_MESSAGE = "Let get() refuse the wait with block=False\n\nget(block=False) raises RateLimited when the limit is reached."
STEPS_C4 = [
    ("client.py", ["p1", "p2"], "Add the RateLimited error and the block parameter of get(). With block=False, get() raises and does not sleep."),
    ("tests/test_client.py", ["p1"], "Test that get(block=False) raises RateLimited and does not sleep."),
]
# Only the user can start the skill (disable-model-invocation in SKILL.md). Thus, each prompt starts with its command,
# and the branch or the text of the marks follows on the same line, as the README tells the user.
COMMAND = "/walkthrough:walkthrough"
FIRST_PROMPT = COMMAND + " " + project.BRANCH


def git(repo, *args):
    env = dict(os.environ, GIT_AUTHOR_DATE=DATE, GIT_COMMITTER_DATE=DATE, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    run = subprocess.run(["git", *GIT_OPTIONS, "-C", repo, *args], env=env, stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if run.returncode != 0:
        raise SystemExit("git %s failed: %s" % (" ".join(args), run.stderr.decode("utf-8", "replace")))
    return run.stdout.decode("utf-8").rstrip("\n")


def commit(repo, message, files):
    for path, text in files.items():
        full = os.path.join(repo, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="") as f:
            f.write(text)
    git(repo, "add", "--", *files)
    git(repo, "commit", "--quiet", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def make_repo(repo):
    """Make the repository with `main` and the branch of the project, and check out the branch. Return the hashes."""
    if os.path.exists(os.path.join(repo, ".git")):
        raise SystemExit("%s is a git repository already" % repo)
    os.makedirs(repo, exist_ok=True)
    git(repo, "init", "--quiet", "-b", "main")
    # The settings of the repository, for the commits that a test run makes: a name, no hooks of the user, no signature
    for key, value in (("user.name", "Test User"), ("user.email", "test@example.com"),
                       ("core.hooksPath", "/dev/null"), ("commit.gpgsign", "false")):
        git(repo, "config", key, value)
    shas = {"base": commit(repo, *project.BASE)}
    git(repo, "checkout", "--quiet", "-b", project.BRANCH)
    for k, (message, files) in enumerate(project.COMMITS, 1):
        shas["c%d" % k] = commit(repo, message, files)
    return shas


def put_steps(review, sid, steps):
    section = next(s for s in review["sections"] if s["id"] == sid)
    section["steps"] = [{"file": path, "parts": parts, "text": text} for path, parts, text in steps]


def build(folder, review):
    review_file.save(folder, review)
    review_page.build(folder)
    return review_file.load(folder)


def marks(review, lines):
    """The text of the marks of the current version of the review, as the page gives it."""
    version = review["version"]
    return "walkthrough-answers %s branch v%d %s %s\n%s\n" % (NAME, version, review["pages"][str(version)]["build"],
                                                             review_answers.check_value(lines), "\n".join(lines))


def record(folder, review, text):
    with open(os.path.join(folder, "answers-v%d.txt" % review["version"]), "w", encoding="utf-8") as f:
        f.write(text)
    review_answers.record(review, review_answers.parse(text), text)
    review_file.save(folder, review)


def make(state, repo):
    """Make the repository at `state`. Return the facts of the case, with the prompt of its test case."""
    if state not in STATES:
        raise SystemExit("%s is not a state: use %s" % (state, ", ".join(STATES)))
    repo = os.path.realpath(repo)
    shas = make_repo(repo)
    facts = {"state": state, "name": NAME, "branch": project.BRANCH, "shas": shas, "head": shas["c3"]}
    if state == "first-page":
        return finish(repo, facts, FIRST_PROMPT)

    folder = review_file.start(repo, branch=project.BRANCH, name=NAME)
    review = review_file.load(folder)
    for sid, steps in STEPS.items():
        put_steps(review, sid, steps)
    review = build(folder, review)
    errors, warnings = review_file.check(review, review_file.section_files(review, repo), repo)
    assert not errors and not warnings, (errors, warnings)
    noted = [item_id for item_id, _ in NOTES]
    text_1 = marks(review, ["ok " + " ".join(i for i in review_file.item_ids(review) if i not in noted)]
                   + ["no %s %s" % note for note in NOTES])
    facts.update(folder=folder, answers_1=text_1, notes=dict(NOTES), take=TAKE, get=GET, page_1=review["pages"]["1"])
    if state == "replies":
        return finish(repo, facts, COMMAND + " " + text_1)

    record(folder, review, text_1)
    for item_id, entry in ENTRIES.items():
        review["items"][item_id]["thread"].append(dict(version=2, **entry))
    review = build(folder, review)
    text_2 = marks(review, ["ok " + TAKE, "pick %s 2" % GET, "pick c2 1"])
    facts.update(answers_2=text_2, picked=ENTRIES[GET]["options"][1], picked_message=ENTRIES["c2"]["options"][0]["text"])
    if state == "picks":
        return finish(repo, facts, COMMAND + " " + text_2)

    record(folder, review, text_2)
    paths = review_apply.apply_pick(review, repo, GET)
    git(repo, "add", "--", *paths)
    git(repo, "commit", "--quiet", "-m", PICK_MESSAGE)
    shas["c4"] = git(repo, "rev-parse", "HEAD")
    review_file.update(review, repo)
    put_steps(review, "c4", STEPS_C4)
    review = build(folder, review)
    text_3 = marks(review, ["ok c4"])
    facts.update(answers_3=text_3, head=shas["c4"])
    return finish(repo, facts, COMMAND + " " + text_3)


def finish(repo, facts, prompt):
    facts["prompt"] = prompt
    facts["commits"] = git(repo, "rev-list", "--reverse", "main..HEAD").split()
    assert git(repo, "status", "--porcelain", "--untracked-files=no") == "", "the repository of the case has changes"
    return facts


def prompt_of(case):
    """The prompt of a test case: the text of its prompt.md after the block of settings."""
    with open(os.path.join(HERE, "..", case, "prompt.md"), encoding="utf-8") as f:
        return f.read().split("---", 2)[2].strip()


def check():
    """Make sure that the prompt of each test case is the prompt of its state. Return the number of differences."""
    wrong = 0
    for case, state in CASES.items():
        with tempfile.TemporaryDirectory() as tmp:
            want = make(state, os.path.join(tmp, "repo"))["prompt"].strip()
        same = prompt_of(case) == want
        wrong += not same
        print("%s: %s" % (case, "the prompt agrees with the state %s" % state if same
                          else "the prompt is different. It must be:\n%s" % want))
    return wrong


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("state", nargs="?", help="the state: %s" % ", ".join(STATES))
    parser.add_argument("folder", nargs="?", help="the folder that becomes the repository")
    parser.add_argument("--facts", help="write the facts of the case, as JSON, into this file")
    parser.add_argument("--check", action="store_true", help="make sure that the prompt of each test case agrees with its state")
    args = parser.parse_args(argv)
    if args.check:
        return 1 if check() else 0
    if not args.state or not args.folder:
        parser.error("give a state and a folder, or --check")
    facts = make(args.state, args.folder)
    if args.facts:
        with open(args.facts, "w", encoding="utf-8") as f:
            json.dump(facts, f, indent=2, ensure_ascii=False)
            f.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
