"""Tests of the layouts of the page, in a browser.

The tests use Playwright with Chromium. If the computer does not have them, Python skips these tests.

Run them from the repository folder:
    python3 -m unittest discover -s plugins/flow-tree/skills/flow-tree/scripts
"""
import json
import os
import re
import tempfile
import unittest

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "..", "assets", "flow-tree-template.html")
SIGNUP = os.path.join(HERE, "..", "assets", "examples", "signup-flow.json")
LAPTOP, PANE, PHONE = (1280, 860), (720, 860), (390, 844)
ALL = ("left", "right", "top", "bottom", "tree", "text")
WITH_BOTH = ("left", "right", "top", "bottom")

# The tree part, the text part and the window, as the reader sees them. A part that is not shown is null.
LOOK = """() => {
  const box = s => { const e = document.querySelector(s); if (!e.offsetParent) return null;
    const r = e.getBoundingClientRect(); return {left: r.left, top: r.top, right: r.right, bottom: r.bottom, width: r.width, height: r.height}; };
  const root = document.documentElement;
  return {tree: box('.treebox'), text: box('#panel'), title: box('[role=tabpanel]:not([hidden]) h2'), width: innerWidth, height: innerHeight,
    sideways: root.scrollWidth - root.clientWidth,
    pressed: [...document.querySelectorAll('[data-lay][aria-pressed=true]')].map(b => b.dataset.lay),
    tree_is_first: !!(document.querySelector('.treebox').compareDocumentPosition(document.querySelector('#panel')) & Node.DOCUMENT_POSITION_FOLLOWING)};
}"""
NODE = "k => { const r = document.querySelector(`#tree .n[data-k=\"${k}\"] .ring`).getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }"


def long_path(n=10):
    """A flow with one path of n screens."""
    return {"start": "s0", "platforms": ["web"],
            "screens": {f"s{i}": {"id": f"S-{i:02}", "name": f"Screen {i}", "short": "Twelve chars", "icon": "tag", "kind": "main", "col": 0,
                                  "row": i, "enter": {}, "exits": [{"act": "Tap “Next”", "out": [{"id": f"next{i}", "to": f"s{i + 1}"}]}]
                                  if i < n - 1 else []} for i in range(n)},
            "edges": [[f"s{i}", f"s{i + 1}", "m"] for i in range(n - 1)],
            "presets": [{"label": "All", "full": "All the screens", "steps": [f"next{i}" for i in range(n - 1)]}]}


@unittest.skipUnless(sync_playwright, "Playwright is not installed")
class LayoutTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.addClassCleanup(cls.playwright.stop)
        try:
            cls.browser = cls.playwright.chromium.launch()
        except Exception as e:
            raise unittest.SkipTest(f"Chromium does not start: {e}")
        cls.addClassCleanup(cls.browser.close)

    def open(self, size=LAPTOP, flow=None, before=None):
        """Open the template, or the template with this flow, in a new browser profile. A script error fails the test."""
        path = TEMPLATE
        if flow:
            folder = tempfile.TemporaryDirectory()
            self.addCleanup(folder.cleanup)
            path = os.path.join(folder.name, "page.html")
            with open(TEMPLATE, encoding="utf-8") as f:
                html = f.read()
            with open(path, "w", encoding="utf-8") as f:
                f.write(re.sub(r'(id="flow">).*?(</script>)', lambda m: m[1] + json.dumps(flow) + m[2], html, count=1, flags=re.S))
        context = self.browser.new_context(viewport={"width": size[0], "height": size[1]}, reduced_motion="reduce")
        self.addCleanup(context.close)
        page = context.new_page()
        page.set_default_timeout(4000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        self.addCleanup(lambda: self.assertEqual(errors, [], "script errors"))
        if before:
            page.add_init_script(before)
        page.goto("file://" + os.path.abspath(path))
        return page

    def select(self, page, layout):
        page.evaluate("scrollTo(0, 0)")
        page.click(f'#lay [data-lay="{layout}"]')
        return page.evaluate(LOOK)

    def test_each_button_puts_the_two_parts_in_their_positions(self):
        for size in (LAPTOP, PANE):
            page = self.open(size)
            full = page.evaluate("(() => { const m = document.querySelector('main'), p = parseFloat(getComputedStyle(m).paddingLeft); return m.clientWidth - 2 * p; })()")
            for layout in ALL:
                with self.subTest(layout, width=size[0]):
                    now = self.select(page, layout)
                    tree, text = now["tree"], now["text"]
                    self.assertEqual(now["pressed"], [layout])
                    self.assertLessEqual(now["sideways"], 0, "the page moves to the side")
                    self.assertEqual((bool(tree), bool(text)), (layout != "text", layout != "tree"), "which parts the page shows")
                    if layout == "left":
                        self.assertLess(tree["right"], text["left"])
                    elif layout == "right":
                        self.assertLess(text["right"], tree["left"])
                    elif layout == "top":
                        self.assertLess(tree["bottom"], text["top"])
                    elif layout == "bottom":
                        self.assertLess(text["top"], tree["top"])
                        self.assertAlmostEqual(tree["bottom"], now["height"], delta=24)
                    if layout not in ("left", "right"):
                        for part in filter(None, (tree, text)):
                            self.assertAlmostEqual(part["width"], full, delta=1)

    def test_the_page_opens_with_the_tree_on_the_left(self):
        now = self.open().evaluate(LOOK)
        self.assertEqual(now["pressed"], ["left"])
        self.assertLess(now["tree"]["right"], now["text"]["left"])

    def test_the_buttons_do_not_move_when_the_layout_changes(self):
        page = self.open()
        places = []
        for layout in ALL:
            self.select(page, layout)
            places.append(page.evaluate("[...document.querySelectorAll('#lay button')].map(b => Math.round(b.getBoundingClientRect().left * 10) / 10)"))
        self.assertEqual(places, [places[0]] * len(ALL))

    def test_the_tree_does_not_cover_the_layout_buttons(self):
        # Also its shadow, which a click goes through: compare the pixels of the word "Layout:" in the same row.
        for size in (LAPTOP, PANE):
            page = self.open(size)
            pictures = {}
            for layout in ALL:
                self.select(page, layout)
                pictures[layout] = page.locator("#lay > span").screenshot()
            self.assertEqual([layout for layout in ALL if pictures[layout] != pictures["text"]], [], f"width {size[0]}")

    def test_the_page_is_still_after_a_layout_change(self):
        # The size of the tree comes from the size of its part, and the other way around: this must not go on without end.
        for size in (LAPTOP, (1280, 777), PANE):
            page = self.open(size)
            for layout in ALL:
                with self.subTest(layout, size=size):
                    self.select(page, layout)
                    page.wait_for_timeout(150)
                    changes = page.evaluate("""() => new Promise(done => { let n = 0; const o = new MutationObserver(() => n++);
                        o.observe(document.querySelector('#tree'), {childList: true, attributes: true}); setTimeout(() => { o.disconnect(); done(n); }, 150); })""")
                    self.assertEqual(changes, 0)

    def test_the_sequence_in_the_page_is_the_sequence_on_the_screen(self):
        page = self.open()
        for layout, tree_is_first in (("left", True), ("right", False), ("top", True), ("bottom", False), ("left", True)):
            with self.subTest(layout):
                self.assertEqual(self.select(page, layout)["tree_is_first"], tree_is_first)

    def test_the_primary_path_is_horizontal_above_and_below_the_text(self):
        page = self.open()
        for layout, horizontal in (("left", False), ("right", False), ("top", True), ("bottom", True), ("tree", True)):
            with self.subTest(layout):
                self.select(page, layout)
                (x0, y0), (x1, y1) = page.evaluate(NODE, "pdp"), page.evaluate(NODE, "conf")
                if horizontal:
                    self.assertAlmostEqual(y0, y1, delta=1)
                    self.assertGreater(x1 - x0, 300)
                else:
                    self.assertAlmostEqual(x0, x1, delta=1)
                    self.assertGreater(y1 - y0, 300)

    def test_the_tree_stays_in_the_window_when_the_reader_moves_down(self):
        for size in (LAPTOP, PANE):
            page = self.open(size)
            for layout in WITH_BOTH:
                with self.subTest(layout, width=size[0]):
                    self.select(page, layout)
                    page.evaluate("scrollTo(0, 1500)")
                    now = page.evaluate(LOOK)
                    self.assertGreaterEqual(now["tree"]["top"], -1)
                    self.assertLessEqual(now["tree"]["bottom"], now["height"] + 1)

    def assert_title_shows(self, now):
        """The title of the card is in the window, and the tree is not on top of it."""
        title, tree = now["title"], now["tree"]
        self.assertGreaterEqual(title["top"], 0)
        self.assertLessEqual(title["bottom"], now["height"])
        if tree and tree["left"] < title["right"] and title["left"] < tree["right"]:
            self.assertTrue(title["top"] >= tree["bottom"] - 1 or title["bottom"] <= tree["top"] + 1, f"the tree covers the title: {now}")

    def test_a_tap_on_a_screen_shows_the_start_of_its_card(self):
        for size in (LAPTOP, PANE):
            for layout in WITH_BOTH:
                for down in (0, 1500):
                    with self.subTest(layout, width=size[0], down=down):
                        page = self.open(size)
                        self.select(page, layout)
                        page.evaluate(f"scrollTo(0, {down})")
                        page.click('#tree .n[data-k="ship"]')
                        self.assertIn("Shipping", page.inner_text("#p-screen h2"))
                        self.assert_title_shows(page.evaluate(LOOK))

    def test_a_link_to_a_screen_in_text_only_moves_the_page_only_if_necessary(self):
        page = self.open()
        self.select(page, "text")
        page.click("#t-screen")
        page.evaluate("document.querySelector('#p-screen .go[data-go=cart]').click()")
        self.assertEqual(page.evaluate("scrollY"), 0, "the start of the text is in the window")
        page.evaluate("scrollTo(0, 1500)")
        page.evaluate("document.querySelector('#p-screen .go').click()")
        self.assert_title_shows(page.evaluate(LOOK))

    def test_tree_only_does_a_path_without_the_text(self):
        page = self.open()
        now = self.select(page, "tree")
        self.assertLess(page.locator(".paths").bounding_box()["y"], page.locator("#tree").bounding_box()["y"])
        page.click('.paths [data-p="0"]')
        self.assertIn("cur", page.get_attribute('#tree .n[data-k="conf"]', "class"))
        self.assertIsNone(page.evaluate(LOOK)["text"])
        self.select(page, "left")
        paths, text = page.locator(".paths").bounding_box(), page.evaluate(LOOK)["text"]
        self.assertGreater(paths["x"], text["left"], "the path buttons go back to the text")

    def test_the_tree_is_larger_in_tree_only_and_all_of_it_is_in_the_window(self):
        with open(SIGNUP, encoding="utf-8") as f:
            signup = json.load(f)  # 3 columns: this tree is higher than the tree of the template
        ring = "document.querySelector('#tree .ring').getBoundingClientRect().width"
        for flow in (None, signup):
            with self.subTest("signup" if flow else "template"):
                page = self.open(flow=flow)
                self.select(page, "top")
                normal = page.evaluate(ring)
                now = self.select(page, "tree")
                larger = page.evaluate(ring)
                self.assertGreater(larger, normal * 1.1)
                self.assertLessEqual(now["tree"]["bottom"], now["height"])
        page.set_viewport_size({"width": LAPTOP[0], "height": 1100})
        page.wait_for_function(f"{ring} > {larger} * 1.1", timeout=2000)  # a higher window: a larger tree

    def test_a_tap_in_tree_only_opens_the_text_below_the_tree(self):
        page = self.open()
        self.select(page, "tree")
        page.click('#tree .n[data-k="pay"]')
        now = page.evaluate(LOOK)
        self.assertIn("Payment", page.inner_text("#p-screen h2"))
        self.assertEqual(now["pressed"], ["top"])
        self.assert_title_shows(now)
        page.reload()
        self.assertEqual(page.evaluate(LOOK)["pressed"], ["tree"], "only a layout button changes the layout that the browser keeps")

    def test_what_changed_shows_the_changes_in_tree_only(self):
        page = self.open()
        self.select(page, "tree")
        page.click("#whatnew")
        self.assertEqual(page.evaluate("document.activeElement.id"), "changelog")
        self.assertTrue(page.evaluate("(() => { const r = document.querySelector('#changelog').getBoundingClientRect(); return r.top >= document.querySelector('.treebox').getBoundingClientRect().bottom - 1 && r.bottom <= innerHeight; })()"))

    def test_the_browser_keeps_the_layout(self):
        page = self.open()
        self.select(page, "bottom")
        page.reload()
        now = page.evaluate(LOOK)
        self.assertEqual(now["pressed"], ["bottom"])
        self.assertFalse(now["tree_is_first"])
        page.evaluate("localStorage.setItem('flow-tree-layout', 'diagonal')")
        page.reload()
        self.assertEqual(page.evaluate(LOOK)["pressed"], ["left"])

    def test_the_layouts_operate_without_browser_storage(self):
        page = self.open(before="Object.defineProperty(window, 'localStorage', {get() { throw new DOMException('denied', 'SecurityError'); }});")
        self.assertEqual(page.evaluate(LOOK)["pressed"], ["left"])
        now = self.select(page, "top")
        self.assertLess(now["tree"]["bottom"], now["text"]["top"])

    def test_a_phone_has_the_tree_above_the_text_and_no_layout_buttons(self):
        page = self.open(PHONE, before="localStorage.setItem('flow-tree-layout', 'bottom')")
        now = page.evaluate(LOOK)
        self.assertFalse(page.is_visible("#lay"))
        self.assertLess(now["tree"]["bottom"], now["text"]["top"])
        self.assertTrue(now["tree_is_first"])
        self.assertAlmostEqual(page.evaluate(NODE, "pdp")[0], page.evaluate(NODE, "conf")[0], delta=1)

    def test_the_layout_comes_back_when_the_window_is_wide_again(self):
        page = self.open()
        self.select(page, "bottom")
        page.set_viewport_size({"width": PHONE[0], "height": PHONE[1]})
        page.wait_for_function("document.querySelector('.treebox').getBoundingClientRect().bottom < document.querySelector('#panel').getBoundingClientRect().top")
        self.assertLessEqual(page.evaluate(LOOK)["sideways"], 0)
        page.set_viewport_size({"width": LAPTOP[0], "height": LAPTOP[1]})
        page.wait_for_function("document.querySelector('.treebox').getBoundingClientRect().top > document.querySelector('#panel').getBoundingClientRect().top")
        self.assertAlmostEqual(page.evaluate(NODE, "pdp")[1], page.evaluate(NODE, "conf")[1], delta=1)

    def test_a_long_path_moves_only_the_tree_part_to_the_side(self):
        page = self.open(PANE, flow=long_path())
        for layout in ("top", "bottom", "tree"):
            with self.subTest(layout):
                self.select(page, layout)
                self.assertGreater(page.evaluate("document.querySelector('#fig').scrollWidth - document.querySelector('#fig').clientWidth"), 100)
                page.click('[data-p="0"]')
                now = page.evaluate(LOOK)
                self.assertLessEqual(now["sideways"], 0)
                x = page.evaluate(NODE, "s9")[0]
                self.assertTrue(now["tree"]["left"] < x < now["tree"]["right"], "the tree part shows the last screen")

    def test_a_low_window_has_room_for_the_text(self):
        page = self.open((1280, 600))
        for layout in ("top", "bottom"):
            with self.subTest(layout):
                self.select(page, layout)
                page.evaluate("scrollTo(0, 1500)")
                self.assertGreaterEqual(600 - page.evaluate(LOOK)["tree"]["height"], 240)

    def test_the_tree_does_not_cover_the_button_with_the_focus(self):
        page = self.open()
        for layout, start, button in (("top", 3000, "#undo"), ("bottom", 0, "#copy")):
            with self.subTest(layout):
                self.select(page, layout)
                page.evaluate(f"scrollTo(0, {start})")
                page.focus(button)
                self.assertTrue(page.evaluate("(() => { const b = document.activeElement, r = b.getBoundingClientRect(); return b.contains(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2)); })()"))


if __name__ == "__main__":
    unittest.main()
