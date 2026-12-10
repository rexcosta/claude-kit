#!/usr/bin/env python3
"""Check a walkthrough page in Chromium: each step shows the file that the Python rebuild gives.

The check opens the page, clicks each step, and compares the lines of the code panel with the lines of
review_page.rebuild for the data of the page, and the number of highlighted lines with the added lines of
the step. It also counts the script errors, and the network requests other than the page itself.

Needs Playwright with Chromium (pip install playwright && python3 -m playwright install chromium).
Run it without -I, because Playwright is a user package. Exit status: 0 when everything matches,
1 when there is a difference (the check prints each one), 2 without Playwright.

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

from review_page import rebuild  # noqa: E402

DATA = re.compile(r'<script type="application/json" id="review">(.*?)</script>', re.S)
# The texts of the lines in the code panel, and the number of highlighted lines
PANEL = """() => ({src: [...document.querySelectorAll('#code-lines .ln .src')].map(e => e.textContent),
                   hl: document.querySelectorAll('#code-lines .ln.hl').length})"""
NO_PLAYWRIGHT = "check_page.py needs Playwright with Chromium: pip install playwright && python3 -m playwright install chromium"


def read_data(path: str) -> Dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        return json.loads(DATA.search(f.read()).group(1))


def expected(data: Dict[str, Any], section: Dict[str, Any], step: Dict[str, Any]) -> Tuple[List[str], int]:
    """The lines that the panel must show for a step, without their line ends, and the number of added lines of the step."""
    lines = [re.sub(r"\r?\n\Z", "", line) for line in rebuild(data, section["id"], step["file"], step["n"])]
    return lines, sum(b - a for _, a, b in step["pieces"])


def differences(item_id: str, want: List[str], shown: List[str], want_hl: int, shown_hl: int) -> List[str]:
    """The differences between what the panel must show and what it shows: the first different line only."""
    found = []  # type: List[str]
    if len(shown) != len(want):
        found.append("%s: the panel shows %d lines, not %d" % (item_id, len(shown), len(want)))
    for n, (a, b) in enumerate(zip(shown, want), 1):
        if a != b:
            found.append("%s: line %d is %s, not %s" % (item_id, n, json.dumps(a, ensure_ascii=False),
                                                        json.dumps(b, ensure_ascii=False)))
            break
    if shown_hl != want_hl:
        found.append("%s: %d highlighted lines, not %d" % (item_id, shown_hl, want_hl))
    return found


def check_steps(page: Any, data: Dict[str, Any], error: type) -> Tuple[int, List[str]]:
    """Click each step and compare its panel. Return the number of steps and the differences."""
    count, found = 0, []  # type: Tuple[int, List[str]]
    for section in data["sections"]:
        for step in section["steps"]:
            count += 1
            try:
                page.click('article[data-id="%s"]' % step["id"], position={"x": 6, "y": 6})
            except error as e:
                found.append("%s: cannot click the item: %s" % (step["id"], str(e).split("\n")[0]))
                continue
            shown = page.evaluate(PANEL)
            want, added = expected(data, section, step)
            found += differences(step["id"], want, shown["src"], added, shown["hl"])
    return count, found


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("page", help="the page (review.html)")
    args = parser.parse_args(argv)
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError:
        print(NO_PLAYWRIGHT, file=sys.stderr)
        return 2
    data = read_data(args.page)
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
            # The page loads nothing from the network. Block the network, so that the check works offline.
            page.route("**/*", lambda r: r.abort() if r.request.url.startswith(("http:", "https:")) else r.continue_())
            page.goto(url)
            count, found = check_steps(page, data, Error)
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
    print("%d steps match. No script errors. No network requests. %.1f KB." % (count, os.path.getsize(args.page) / 1000))
    return 0


if __name__ == "__main__":
    sys.exit(main())
