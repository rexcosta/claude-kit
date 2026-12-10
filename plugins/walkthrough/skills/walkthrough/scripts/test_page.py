"""Tests of the walkthrough page: the template, the page in a browser, and check_page.py.

The tests in a browser use Playwright with Chromium. If the computer does not have them, Python skips these tests.

Run them from the repository folder:
    python3 -m unittest discover -s plugins/walkthrough/skills/walkthrough/scripts
"""
import copy
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

import fixture
import review_file
import review_page
from review_diff import lines
from review_git import blob_at

HERE = os.path.dirname(os.path.abspath(__file__))
CHECK_PAGE = os.path.join(HERE, "check_page.py")
WIDE, NARROW = (1280, 800), (800, 900)
# A tag that loads a file from a server (a link <a> does not load a file), a CSS @import,
# or a CSS url() to a server. The same as in flow-tree's test_template.py.
LOAD = re.compile(r"<(?!a\b)[a-z]+\b[^>\n]*\b(?:href|src)\s*=\s*[\"']?(?:https?:)?//[^\s\"'>]*"
                  r"|@import\b[^;\n]*"
                  r"|url\(\s*[\"']?(?:https?:)?//[^)\n]*", re.I)
# The texts of the lines in the code panel, and the number of highlighted lines
PANEL = """() => ({src: [...document.querySelectorAll('#code-lines .ln .src')].map(e => e.textContent),
                   hl: document.querySelectorAll('#code-lines .ln.hl').length})"""
TEXTS = "rows => rows.map(r => r.textContent)"
# Whether a row is inside the visible box of the code panel
IN_VIEW = """row => { const r = row.getBoundingClientRect();
  return ['code', 'code-lines'].every(id => { const box = document.getElementById(id).getBoundingClientRect();
    return r.top >= box.top && r.bottom <= box.bottom; }); }"""


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def page_data(path):
    return json.loads(re.search(r'<script type="application/json" id="review">(.*?)</script>', read(path), re.S).group(1))


def shown(line):
    """A line as the panel shows it: without "\\n", and without a "\\r" just before it."""
    return re.sub(r"\r?\n\Z", "", line)


def luminance(color):
    """The relative luminance (WCAG 2) of a CSS color "rgb(r, g, b)"."""
    channels = [int(v) / 255 for v in re.findall(r"\d+", color)[:3]]
    r, g, b = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def settle(page):
    """Wait two animation frames, so that the page has handled its scroll events."""
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")


class TemplateTest(unittest.TestCase):
    def test_the_template_loads_nothing(self):
        self.assertEqual(LOAD.findall(read(review_page.TEMPLATE)), [])


class CheckPageCommandTest(unittest.TestCase):
    def test_check_page_needs_playwright(self):
        # None in sys.modules makes the import of Playwright fail, as on a computer without it.
        code = ("import runpy, sys; sys.modules['playwright'] = None; sys.argv = ['check_page.py', 'review.html'];"
                " runpy.run_path(%r, run_name='__main__')" % CHECK_PAGE)
        result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("Playwright", result.stderr)


@unittest.skipUnless(sync_playwright, "Playwright is not installed")
class PageTest(unittest.TestCase):
    """The browser and the fixture page, for the tests below."""
    LAUNCH = {}  # the options of the browser

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.shas, cls.folder, cls.page_path = fixture.make_page(os.path.realpath(tmp.name))
        cls.data = page_data(cls.page_path)
        cls.playwright = sync_playwright().start()
        cls.addClassCleanup(cls.playwright.stop)
        try:
            cls.browser = cls.playwright.chromium.launch(**cls.LAUNCH)
        except Exception as e:
            raise unittest.SkipTest(f"Chromium does not start: {e}")
        cls.addClassCleanup(cls.browser.close)

    def open(self, path=None, size=WIDE, on=None, errors=None, **profile):
        """Open the fixture page, or the page at `path`, in a new browser profile. `on` maps page events to handlers
        that listen from the start. A script error fails the test, unless the test gives a list `errors` that
        collects the script errors for its own checks."""
        context = self.browser.new_context(viewport={"width": size[0], "height": size[1]}, **{"reduced_motion": "reduce", **profile})
        self.addCleanup(context.close)
        page = context.new_page()
        page.set_default_timeout(4000)
        if errors is None:
            errors = []
            self.addCleanup(lambda: self.assertEqual(errors, [], "script errors"))
        page.on("pageerror", lambda e: errors.append(str(e)))
        for event, handler in (on or {}).items():
            page.on(event, handler)
        page.goto("file://" + os.path.abspath(path or self.page_path))
        return page

    def show(self, page, item_id):
        """Click an item near its top left corner, so that it becomes the current item."""
        page.click(f'article[data-id="{item_id}"]', position={"x": 6, "y": 6})

    def variant(self, name, change):
        """Build the page of a copy of the fixture review, in a new review folder of the same repository.
        `change` changes the copy before the build."""
        review = review_file.load(self.folder)
        review["name"] = name
        change(review)
        folder = os.path.join(os.path.dirname(self.folder), name)
        os.makedirs(folder)
        review_file.save(folder, review)
        return review_page.build(folder)[0]

    def current(self, page):
        return page.get_attribute("article.item.current", "data-id")


class PanelTest(PageTest):
    def test_the_page_makes_no_requests(self):
        urls = []
        page = self.open(on={"request": lambda r: urls.append(r.url)})
        for item_id in ("c1.s1", "c2.s3", "c3", "c3.s4", "branch", "c1.s1"):
            self.show(page, item_id)
        page.click("#code-lines button.cut")
        self.assertEqual(urls, [page.url])

    def test_each_step_shows_its_file(self):
        page = self.open()
        for section in self.data["sections"]:
            for step in section["steps"]:
                with self.subTest(step["id"]):
                    self.show(page, step["id"])
                    panel = page.evaluate(PANEL)
                    want = review_page.rebuild(self.data, section["id"], step["file"], step["n"])
                    self.assertEqual(panel["src"], [shown(line) for line in want])
                    self.assertEqual(panel["hl"], sum(b - a for _, a, b in step["pieces"]))

    def test_removed_lines_show_as_a_mark(self):
        page = self.open()
        self.show(page, "c1.s1")
        cut = page.locator("#code-lines button.cut")
        self.assertEqual(cut.count(), 1)
        self.assertEqual(cut.get_attribute("data-lines"), "1")
        self.assertTrue(cut.evaluate("b => b.nextElementSibling.matches('.ln.hl')"), "the mark is not just before the highlighted line")
        cut.click()
        self.assertEqual(page.eval_on_selector_all("#code-lines .removed", TEXTS), ["    return 1"])
        self.assertIn("open", cut.get_attribute("class").split())
        cut.click()
        self.assertEqual(page.locator("#code-lines .removed").count(), 0, "a second click hides the removed lines")
        self.show(page, "c3.s6")
        self.assertIn("File removed", page.text_content("#code-file"))
        self.assertEqual(page.locator('#code-lines button.cut[data-lines="3"]').count(), 1)
        self.assertEqual(page.locator("#code-lines .ln").count(), 0)
        page.click("#code-lines button.cut")
        self.assertEqual(page.eval_on_selector_all("#code-lines .removed", TEXTS), ["x", "y", "z"])

    def test_a_file_that_a_commit_empties_is_not_removed(self):
        # A commit that writes "" to win.txt keeps the file (git status M): its step shows the mark, not "File removed".
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        shas, folder = fixture.make_review(os.path.realpath(tmp.name))
        with open(os.path.join(shas["repo"], "win.txt"), "wb"):
            pass
        fixture.run_git(shas["repo"], "commit", "--quiet", "-am", "Empty win.txt")
        review = review_file.load(folder)
        self.assertEqual(review_file.update(review, shas["repo"]), ["Added c5: Empty win.txt"])
        review["sections"][4].update(steps=[{"id": "c5.s1", "file": "win.txt", "parts": ["p1"], "text": "Step c5.s1."}], next=2)
        review_file.save(folder, review)
        page = self.open(review_page.build(folder)[0])
        self.show(page, "c5.s1")
        self.assertEqual(page.text_content("#code-file"), "win.txt")
        self.assertEqual(page.locator("#code-lines .ln").count(), 0)
        self.assertEqual(page.locator('#code-lines button.cut[data-lines="3"]').count(), 1)

    def test_summary_steps_show_no_content(self):
        page = self.open()
        for step_id, summary in (("c3.s4", "binary, 16 bytes → 20 bytes"), ("c3.s9", "mode 100644 → 100755"),
                                 ("c3.s3", "new empty file")):
            with self.subTest(step_id):
                self.show(page, step_id)
                head = page.text_content("#code-file")
                self.assertIn(summary, head)
                self.assertEqual(head.count("100644 → 100755"), 1 if step_id == "c3.s9" else 0)
                self.assertEqual(page.locator("#code-lines .ln").count(), 0)

    def test_code_with_html_shows_as_text(self):
        dialogs = []
        page = self.open(on={"dialog": lambda d: (dialogs.append(d.message), d.dismiss())})
        scripts = page.evaluate("document.scripts.length")
        self.show(page, "c2.s3")
        self.assertEqual(page.evaluate(PANEL)["src"].count('<script>alert("x")</script></script><!--'), 1)
        self.assertEqual(page.evaluate("document.scripts.length"), scripts)
        self.assertEqual(dialogs, [])

    def test_the_step_after_a_merge(self):
        page = self.open()
        self.show(page, "c4.s1")
        at_c4 = blob_at(self.shas["repo"], self.shas["c4"], "app.py").decode("utf-8")
        self.assertEqual(page.evaluate(PANEL)["src"], [shown(line) for line in lines(at_c4)])

    def test_positions_and_titles(self):
        page = self.open()
        self.assertEqual(page.text_content('article[data-id="c2.s2"] .pos'), "Step 2 of 3")
        self.assertEqual(page.text_content('section.commit[data-id="c2"] h2'), "Commit 2 of 4: Add a big test file and a script tag")
        self.assertEqual(page.text_content('article[data-id="c2"] .pos'), "Commit 2 of 4")
        self.assertEqual([page.text_content(s) for s in ("#title", "#kind", "#ver")], ["fixture", "Branch review", "Version 1"])
        self.assertEqual(page.eval_on_selector_all("article.item", "items => items.map(i => i.dataset.id)"),
                         review_file.item_ids(review_file.load(self.folder)))

    def test_commit_and_branch_items(self):
        page = self.open()
        self.show(page, "c3")
        files = page.eval_on_selector_all("#code-lines li", TEXTS)
        self.assertEqual(len(files), 10)
        self.assertIn("old.txt +0 −3", files)
        self.assertIn(self.shas["c3"][:7], page.text_content('article[data-id="c3"]'))
        self.show(page, "branch")
        self.assertEqual(page.locator("#code-lines li").count(), 4)
        self.assertEqual(page.text_content('article[data-id="branch"] .text'), "feature, from " + self.data["branch"]["base"][:7])

    def test_the_panel_stays_in_view(self):
        page = self.open(size=WIDE)
        page.evaluate("window.scrollBy(0, 1500)")
        settle(page)
        top = page.evaluate("document.getElementById('code').getBoundingClientRect().top")
        self.assertTrue(0 <= top <= 80, top)
        last = page.evaluate("[...document.querySelectorAll('article.item')].filter(a => a.getBoundingClientRect().top <= 280).pop().dataset.id")
        self.assertEqual(self.current(page), last)

    def test_a_click_keeps_its_item_after_the_scroll_before_it(self):
        # Playwright and the browser scroll an item into view before a click. The scroll event of that scroll
        # can come after the click: then it must not take the current item away from the clicked item.
        page = self.open(size=WIDE)
        page.evaluate("""() => { const item = document.querySelector('article[data-id="c3.s6"]');
                                 item.scrollIntoView({block: 'end'}); item.click(); }""")
        settle(page)
        self.assertEqual(self.current(page), "c3.s6")
        self.assertIn("old.txt", page.text_content("#code-file"))
        page.evaluate("window.scrollBy(0, -300)")
        settle(page)
        self.assertNotEqual(self.current(page), "c3.s6", "a scroll after the click does not apply the 35 % rule")

    def test_the_page_opens_at_the_first_item_that_is_not_approved(self):
        items = [self.data["branch"]] + [i for s in self.data["sections"] for i in s["steps"] + [s["commit"]]]

        def approve_all_but_the_last(review):
            review["items"] = {i["id"]: {"thread": [{"version": 1, "answer": "ok", "hash": i["hash"]}]} for i in items[:-1]}
        page = self.open(self.variant("approved", approve_all_but_the_last))
        settle(page)
        self.assertEqual(self.current(page), "c4")
        self.assertAlmostEqual(page.evaluate("document.querySelector('article.current').getBoundingClientRect().top"), 280, delta=2)

    def test_a_narrow_window(self):
        page = self.open(size=NARROW)
        self.show(page, "c1.s2")
        text_bottom = page.evaluate("document.querySelector('article[data-id=\"c1.s2\"] .text').getBoundingClientRect().bottom")
        self.assertGreaterEqual(page.evaluate("document.getElementById('code').getBoundingClientRect().top"), text_bottom)
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 800)
        page.evaluate("window.scrollBy(0, 600)")
        settle(page)
        self.assertEqual(self.current(page), "c1.s2", "a scroll in a narrow window changes the current item")
        # In the item, the panel must not get the styles of the item's parts, nor share the class of its note.
        self.show(page, "c3.s4")
        self.assertLess(page.evaluate("document.querySelector('#code .code-head').getBoundingClientRect().height"), 60)
        self.assertEqual(page.eval_on_selector_all('article[data-id="c3.s4"] .note', "notes => notes.map(n => n.tagName)"), ["TEXTAREA"])
        self.show(page, "branch")
        sizes = page.eval_on_selector_all("#code-lines li:first-child > span", "spans => spans.map(s => getComputedStyle(s).fontSize)")
        self.assertEqual(len(sizes), 2)
        self.assertEqual(sizes[0], sizes[1], "the hash and the subject of a commit in the list")

    def test_an_item_that_cannot_be_shown_changes_nothing(self):
        # Bad data: page.html in c2 gets the start of an option step, so the view of c2.s3 throws. The panel must
        # not show the old lines under the new name: the page builds the view first, and then changes the item.
        data = copy.deepcopy(self.data)
        data["sections"][1]["files"]["page.html"]["start"] = {"prev": True}
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        errors = []
        page = self.open(review_page.write_page(folder.name, data), errors=errors)
        self.show(page, "c1.s1")
        before = page.evaluate(PANEL)
        self.show(page, "c2.s3")
        self.assertEqual(len(errors), 1, errors)
        self.assertEqual(self.current(page), "c1.s1")
        self.assertEqual(page.text_content("#code-file"), "app.py")
        self.assertEqual(page.evaluate(PANEL), before)

    def test_the_panel_moves_when_the_window_changes_its_width(self):
        page = self.open(size=WIDE)
        self.show(page, "c1.s1")
        where = "(() => { const code = document.getElementById('code'); return code.closest('article')?.dataset.id || code.parentElement.tagName; })()"
        self.assertEqual(page.evaluate(where), "BODY")
        page.set_viewport_size({"width": NARROW[0], "height": NARROW[1]})
        page.wait_for_function(where + " === 'c1.s1'")
        page.set_viewport_size({"width": WIDE[0], "height": WIDE[1]})
        page.wait_for_function(where + " === 'BODY'")
        self.assertEqual(page.text_content("#code-file"), "app.py")

    def test_two_changes_in_one_step(self):
        def one_step(review):
            c1 = review["sections"][0]
            c1["steps"][0]["parts"] = ["p1", "p2"]
            del c1["steps"][1]
        page = self.open(self.variant("two-changes", one_step))
        self.assertFalse(page.is_visible("#code-next"))
        self.show(page, "c1.s1")
        self.assertTrue(page.is_visible("#code-next"))
        self.assertEqual(page.text_content("#code-next"), "Change 1 of 2")
        second = page.locator("#code-lines .ln.hl").nth(1)
        self.assertFalse(second.evaluate(IN_VIEW))
        page.click("#code-next")
        self.assertEqual(page.text_content("#code-next"), "Change 2 of 2")
        self.assertTrue(second.evaluate(IN_VIEW))

    def test_dark_mode(self):
        for scheme in ("dark", "light"):
            with self.subTest(scheme):
                page = self.open(color_scheme=scheme)
                value = luminance(page.evaluate("getComputedStyle(document.body).backgroundColor"))
                if scheme == "dark":
                    self.assertLess(value, 0.2)
                else:
                    self.assertGreater(value, 0.8)

    def test_check_page_on_the_fixture(self):
        result = subprocess.run([sys.executable, CHECK_PAGE, self.page_path], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("steps match", result.stdout)
        self.assertRegex(result.stdout, r"^16 steps match\. No script errors\. No network requests\. \d+\.\d KB\.\n$")

    def test_check_page_reports_a_difference(self):
        # A copy of the page whose panel shows "changed" in its first line: check_page.py prints the differences.
        wrong = ("<script>new MutationObserver(() => { const s = document.querySelector('#code-lines .ln .src');"
                 " if (s && s.textContent !== 'changed') s.textContent = 'changed'; })"
                 ".observe(document.getElementById('code-lines'), {childList: true, subtree: true});</script>\n</body>")
        path = os.path.join(os.path.dirname(self.page_path), "wrong.html")
        with open(path, "w", encoding="utf-8") as f:
            f.write(read(self.page_path).replace("</body>", wrong, 1))
        result = subprocess.run([sys.executable, CHECK_PAGE, path], capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('c1.s1: line 1 is "changed", not "def f1():"\n', result.stdout)
        self.assertNotIn("steps match", result.stdout)


if __name__ == "__main__":
    unittest.main()
