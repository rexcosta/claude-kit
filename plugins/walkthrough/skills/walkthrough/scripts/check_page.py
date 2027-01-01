#!/usr/bin/env python3
"""Check a walkthrough page in Chromium: each step shows the file that the Python rebuild gives.

The check opens the page, selects each step in the dropdown of the items, and compares the lines of the code
panel with the lines of review_page.rebuild for the data of the page, the highlighted lines with the added lines
of the pieces of the step, the removed lines that the panel shows with the lines that the step removes, and the
file name of the panel with the file of the step. Then, for each item with options of Claude, it selects the item
and clicks each step of each option, and compares the panel in the same way with review_page.rebuild_option, all
the added lines of the step, and all its removed lines. It also counts the script errors, and the network requests
other than the page itself. A WebSocket is a network request.

The check opens only a file that is the text that `build` writes for its data: the template of the skill, with the
code of Prism, the title, and the data. Such a page runs only the scripts of the skill. The script has a rule in the
`allowed-tools` of the skill, so Claude Code does not get the approval of the user before it starts. Thus it must
not run the scripts of a file that a person or a program put into the repository.

Needs Playwright with Chromium (pip install playwright && python3 -m playwright install chromium).
Run it without -I, because Playwright is a user package. Exit status: 0 when everything matches,
1 when there is a difference (the check prints each one) or when `build` did not write the file, 2 without Playwright.

Usage: python3 check_page.py PAGE
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import argparse  # noqa: E402
import json  # noqa: E402
import pathlib  # noqa: E402
import re  # noqa: E402
from typing import Any, Dict, List, Optional, Tuple  # noqa: E402

from review_page import items_of, option_before, page_text, rebuild, rebuild_option  # noqa: E402

DATA = re.compile(r'<script type="application/json" id="review">(.*?)</script>', re.S)
# The texts of the lines in the code panel, the texts of its highlighted lines, the texts of the removed lines that it
# shows below their marks, and its file name. In a new browser, the panel shows the removed lines.
PANEL = """() => ({src: [...document.querySelectorAll('#code-lines .ln .src')].map(e => e.textContent),
                   hl: [...document.querySelectorAll('#code-lines .ln.hl .src')].map(e => e.textContent),
                   removed: [...document.querySelectorAll('#code-lines .removed .src')].map(e => e.textContent),
                   file: (document.querySelector('#code-file .path') || {textContent: null}).textContent})"""
OSTEP = 'article[data-id="%s"] .option[data-n="%d"] .ostep[data-k="%d"]'
NO_PLAYWRIGHT = "check_page.py needs Playwright with Chromium: pip install playwright && python3 -m playwright install chromium"
NOT_A_PAGE = "%s is not a page that build of this version of the skill wrote. The check did not open it."


def own_page(path: str) -> Optional[Dict[str, Any]]:
    """The data of the page at `path`, if the file is the text that `build` writes for this data. None for each
    other file: a file that is not there, that is not text, that has no data, or that has a different text, for
    example one more script."""
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except (OSError, ValueError):  # UnicodeDecodeError is a ValueError
        return None
    found = DATA.search(text)
    if not found:
        return None
    try:
        data = json.loads(found.group(1))
        return data if isinstance(data, dict) and page_text(data) == text else None
    except (ValueError, KeyError, RecursionError):  # not JSON, no name or no version, or too many levels
        return None


def src(line: str) -> str:
    """A line as the panel shows it: without "\\n", and without a "\\r" just before it."""
    return re.sub(r"\r?\n\Z", "", line)


def expected(data: Dict[str, Any], section: Dict[str, Any],
             step: Dict[str, Any]) -> Tuple[List[str], List[str], List[str]]:
    """The lines that the panel must show for a step, the lines that it must highlight (the added lines of the
    pieces, in the order of the file), and the removed lines that it must show, without their line ends. The piece
    with the first added line of a part removes the lines of the part. These are lines of the file at the start of
    the section: for a file with a new path, the text at its old path."""
    lines = [src(line) for line in rebuild(data, section["id"], step["file"], step["n"])]
    parts = section["files"][step["file"]]["parts"]
    pieces = sorted(step["pieces"], key=lambda piece: (parts[piece[0]]["at"], piece[1]))
    before = rebuild(data, section["id"], step["file"], 0)
    removed = [src(line) for p, a, b in pieces if a == 0
               for line in before[parts[p]["at"]:parts[p]["at"] + parts[p]["del"]]]
    return lines, [src(line) for p, a, b in pieces for line in parts[p]["add"][a:b]], removed


def _quote(text: Optional[str]) -> str:
    return json.dumps(text, ensure_ascii=False)


def _first_difference(item_id: str, what: str, shown: List[str], want: List[str]) -> List[str]:
    for n, (a, b) in enumerate(zip(shown, want), 1):
        if a != b:
            return ["%s: %s %d is %s, not %s" % (item_id, what, n, _quote(a), _quote(b))]
    return []


def differences(item_id: str, file: str, want: List[str], want_hl: List[str], want_removed: List[str],
                shown: Dict[str, Any]) -> List[str]:
    """The differences between what the panel must show and what it shows: the file name, the lines (their number
    and the first different line), the highlighted lines (their number, or else the first different one), and the
    removed lines (the same as for the highlighted lines)."""
    found = []  # type: List[str]
    if shown["file"] != file:
        found.append("%s: the panel shows the file %s, not %s" % (item_id, _quote(shown["file"]), _quote(file)))
    if len(shown["src"]) != len(want):
        found.append("%s: the panel shows %d lines, not %d" % (item_id, len(shown["src"]), len(want)))
    found += _first_difference(item_id, "line", shown["src"], want)
    if len(shown["hl"]) != len(want_hl):
        found.append("%s: %d highlighted lines, not %d" % (item_id, len(shown["hl"]), len(want_hl)))
    else:
        found += _first_difference(item_id, "highlighted line", shown["hl"], want_hl)
    if len(shown["removed"]) != len(want_removed):
        found.append("%s: %d removed lines, not %d" % (item_id, len(shown["removed"]), len(want_removed)))
    else:
        found += _first_difference(item_id, "removed line", shown["removed"], want_removed)
    return found


def check_steps(page: Any, data: Dict[str, Any], error: type) -> Tuple[int, List[str]]:
    """Select each step in the dropdown and compare its panel. Return the number of steps and the differences."""
    count, found = 0, []  # type: Tuple[int, List[str]]
    for section in data["sections"]:
        for step in section["steps"]:
            count += 1
            try:
                page.select_option("#jump", step["id"])
            except error as e:
                found.append("%s: cannot select the item: %s" % (step["id"], str(e).split("\n")[0]))
                continue
            want, want_hl, want_removed = expected(data, section, step)
            found += differences(step["id"], step["file"], want, want_hl, want_removed, page.evaluate(PANEL))
    return count, found


def check_option_steps(page: Any, data: Dict[str, Any], error: type) -> Tuple[int, List[str]]:
    """Select each item with options, click each step of each option, and compare its panel: all the added lines
    of the step are highlighted, and the panel shows all the lines that the step removes from the file before it.
    Return the number of option steps and the differences."""
    count, found = 0, []  # type: Tuple[int, List[str]]
    for item in items_of(data):
        if not any(option.get("steps") for option in item["options"] or []):
            continue
        try:
            page.select_option("#jump", item["id"])
        except error as e:
            found.append("%s: cannot select the item: %s" % (item["id"], str(e).split("\n")[0]))
            continue
        for option in item["options"] or []:
            for k, step in enumerate(option.get("steps") or [], 1):
                count += 1
                name = "%s option %d step %d" % (item["id"], option["n"], k)
                try:
                    page.click(OSTEP % (item["id"], option["n"], k))
                except error as e:
                    found.append("%s: cannot click the option step: %s" % (name, str(e).split("\n")[0]))
                    continue
                want = [src(line) for line in rebuild_option(data, item["id"], option["n"], k)]
                parts = sorted(step["parts"], key=lambda p: p["at"])
                want_hl = [src(line) for part in parts for line in part["add"]]
                before = option_before(data, item["id"], option["n"], k)
                want_removed = [src(line) for part in parts for line in before[part["at"]:part["at"] + part["del"]]]
                found += differences(name, step["file"], want, want_hl, want_removed, page.evaluate(PANEL))
    return count, found


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("page", help="the page (review.html)")
    args = parser.parse_args(argv)
    data = own_page(args.page)  # before the browser: no browser opens a file that `build` did not write
    if data is None:
        print(NOT_A_PAGE % args.page)
        return 1
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError:
        print(NO_PLAYWRIGHT, file=sys.stderr)
        return 2
    url = pathlib.Path(os.path.abspath(args.page)).as_uri()
    errors, requests = [], []  # type: Tuple[List[str], List[str]]
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Error as e:
            print("Chromium does not start: %s\n%s" % (str(e).split("\n")[0], NO_PLAYWRIGHT), file=sys.stderr)
            return 2
        try:
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.set_default_timeout(5000)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("request", lambda r: requests.append(r.url))
            # The function of page.route does not get a WebSocket, and a WebSocket is not a request of the page.
            page.on("websocket", lambda socket: requests.append(socket.url))
            # The page loads nothing from the network. Block the network, so that the check works offline.
            page.route("**/*", lambda r: r.abort() if r.request.url.startswith(("http:", "https:")) else r.continue_())
            page.goto(url)
            count, found = check_steps(page, data, Error)
            option_count, option_found = check_option_steps(page, data, Error)
            found += option_found
            own = page.url
        finally:
            browser.close()
    for message in dict.fromkeys(errors):  # each message once, in order
        times = errors.count(message)
        found.append("script error: %s" % message + (" (%d times)" % times if times > 1 else ""))
    found += ["network request: %s" % u for u in requests if u != own]
    if found:
        print("\n".join(found))
        return 1
    options = "%d option steps match. " % option_count if option_count else ""
    print("%d steps match. %sNo script errors. No network requests. %.1f KB." % (count, options, os.path.getsize(args.page) / 1000))
    return 0


if __name__ == "__main__":
    sys.exit(main())
