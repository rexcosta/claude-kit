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
LAPTOP, SCREEN, PANE, PHONE = (1280, 860), (1920, 1080), (720, 860), (390, 844)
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
# The pop-up of Tree only: whether the reader sees it, its box, its title and its tabs; and each topic with its box and its circle
POPUP = """() => {
  const p = document.querySelector('#panel'), seen = e => e.getClientRects().length > 0, box = e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; };
  const part = p.querySelector('[role=tabpanel]:not([hidden])');
  return {open: seen(p) && getComputedStyle(p).position === 'fixed', box: box(p), title: part.querySelector('h2').textContent, text: part.textContent, down: part.scrollTop,
    tabs: [...p.querySelectorAll('[role=tab]')].filter(seen).map(t => t.textContent),
    topics: Object.fromEntries([...document.querySelectorAll('#tree .n')].map(g => [g.dataset.k, {box: box(g), circle: box(g.querySelector('.ring'))}]))};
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


def template():
    """The flow of the template, the first example."""
    with open(TEMPLATE, encoding="utf-8") as f:
        return json.loads(re.search(r'id="flow">(.*?)</script>', f.read(), re.S).group(1))


def signup():
    """The second example. It has 3 columns: its tree is higher than the tree of the template."""
    with open(SIGNUP, encoding="utf-8") as f:
        return json.load(f)


@unittest.skipUnless(sync_playwright, "Playwright is not installed")
class PageTest(unittest.TestCase):
    """The browser and the page, for the tests below."""
    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.addClassCleanup(cls.playwright.stop)
        try:
            cls.browser = cls.playwright.chromium.launch()
        except Exception as e:
            raise unittest.SkipTest(f"Chromium does not start: {e}")
        cls.addClassCleanup(cls.browser.close)

    def open(self, size=LAPTOP, flow=None, before=None, **profile):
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
        context = self.browser.new_context(viewport={"width": size[0], "height": size[1]}, **{"reduced_motion": "reduce", **profile})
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


class LayoutTest(PageTest):
    def test_each_button_puts_the_two_parts_in_their_positions(self):
        for size in (LAPTOP, PANE):
            page = self.open(size)
            full = page.evaluate("(() => { const m = document.querySelector('header'), p = parseFloat(getComputedStyle(m).paddingLeft); return m.clientWidth - 2 * p; })()")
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
                    if layout not in ("left", "right", "tree"):
                        for part in filter(None, (tree, text)):
                            self.assertAlmostEqual(part["width"], full, delta=1)

    def test_the_page_opens_with_only_the_tree(self):
        now = self.open().evaluate(LOOK)
        self.assertEqual(now["pressed"], ["tree"])
        self.assertIsNone(now["text"])

    def test_tree_only_fills_the_window(self):
        for name, flow in (("template", None), ("signup", signup()), ("long path", long_path())):
            for size in (LAPTOP, SCREEN, PANE):
                with self.subTest(name, size=size):
                    page = self.open(size, flow=flow)
                    tree = page.evaluate(LOOK)["tree"]
                    self.assertEqual([round(tree[side]) for side in ("left", "right", "bottom")], [0, *size])
                    self.assertEqual(page.evaluate("document.documentElement.scrollHeight"), size[1], "the page does not scroll")

    def test_tree_only_gets_smaller_with_the_window(self):
        page = self.open(SCREEN)
        for size in (LAPTOP, (1280, 640), PANE):
            with self.subTest(size=size):
                page.set_viewport_size({"width": size[0], "height": size[1]})
                page.wait_for_timeout(150)
                self.assertEqual(page.evaluate("document.documentElement.scrollHeight"), size[1], "the page does not scroll")
                self.assertEqual(self.count_drawings(page), 0)

    def test_a_low_window_shows_the_full_tree_when_the_reader_moves_down(self):
        page = self.open((1280, 420))
        fig = page.evaluate("(() => { const f = document.querySelector('#fig'); return [f.scrollHeight, f.clientHeight]; })()")
        self.assertEqual(*fig, "the tree is not cut off")
        self.assertGreater(page.evaluate("document.documentElement.scrollHeight"), 420)

    def test_a_flow_without_example_paths_has_no_row_for_them(self):
        page = self.open(flow={**long_path(), "presets": []})
        self.assertFalse(page.is_visible(".paths"))
        tree = page.evaluate(LOOK)["tree"]
        self.assertEqual(round(tree["bottom"]), LAPTOP[1])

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

    def count_drawings(self, page):
        """How many times the page draws the tree in 150 ms."""
        return page.evaluate("""() => new Promise(done => { let n = 0; const o = new MutationObserver(() => n++);
            o.observe(document.querySelector('#tree'), {childList: true, attributes: true}); setTimeout(() => { o.disconnect(); done(n); }, 150); })""")

    def test_the_page_is_still_after_a_layout_change(self):
        # The size of the tree comes from the size of its part, and the other way around: this must not go on without end.
        for size in (LAPTOP, (1280, 777), PANE):
            page = self.open(size)
            for layout in ALL:
                with self.subTest(layout, size=size):
                    self.select(page, layout)
                    page.wait_for_timeout(150)
                    self.assertEqual(self.count_drawings(page), 0)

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
        ring = "document.querySelector('#tree .ring').getBoundingClientRect().width"
        for flow in (None, signup()):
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

    def test_the_page_opens_in_tree_only_each_time(self):
        # The selected layout lasts until the page opens again. The browser does not keep it.
        page = self.open()
        self.select(page, "bottom")
        self.assertIsNone(page.evaluate("localStorage.getItem('flow-tree-layout')"), "the browser keeps the layout")
        page.reload()
        self.assertEqual(page.evaluate(LOOK)["pressed"], ["tree"])
        # A layout that an earlier version of the page kept in the browser
        page = self.open(before="localStorage.setItem('flow-tree-layout', 'left')")
        self.assertEqual(page.evaluate(LOOK)["pressed"], ["tree"])

    def test_the_layouts_operate_without_browser_storage(self):
        page = self.open(before="Object.defineProperty(window, 'localStorage', {get() { throw new DOMException('denied', 'SecurityError'); }});")
        self.assertEqual(page.evaluate(LOOK)["pressed"], ["tree"])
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


def overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


class PopupTest(PageTest):
    """The pop-up of Tree only: the card of a topic, when the reader points at the topic or clicks it."""
    EXAMPLES = (("template", None), ("signup", signup()), ("long path", long_path()))

    def middle(self, box):
        return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2

    def covers(self, box, circle):
        """The middle of the circle is below the pop-up: the reader cannot point at it."""
        x, y = self.middle(circle)
        return box[0] <= x <= box[2] and box[1] <= y <= box[3]

    def point_at(self, page, key):
        """Move the mouse to a topic from an empty part of the page, and wait for its card."""
        page.mouse.move(page.viewport_size["width"] - 4, 4)
        page.keyboard.press("Escape")
        page.hover(f'#tree .n[data-k="{key}"] .ring')
        return self.wait_for(page, key)

    def wait_for(self, page, key):
        page.wait_for_function("""k => { const s = JSON.parse(document.querySelector('#flow').textContent).screens[k], p = document.querySelector('#panel');
            return p.getClientRects().length && p.querySelector('[role=tabpanel]:not([hidden]) h2').textContent.startsWith(`${s.id} · ${s.name}`); }""", arg=key)
        return page.evaluate(POPUP)

    def away(self, page):
        """Move the mouse to an empty part of the page, and wait longer than the pop-up waits."""
        page.mouse.move(page.viewport_size["width"] - 4, 4)
        page.wait_for_timeout(600)
        return page.evaluate(POPUP)

    def count_openings(self, page):
        page.evaluate("""() => { if (window.watch) watch.disconnect(); window.openings = 0; let was = false; const p = document.querySelector('#panel');
            window.watch = new MutationObserver(() => { const now = p.getClientRects().length > 0; if (now && !was) openings++; was = now; }); watch.observe(p, {attributes: true}); }""")

    def test_the_pop_up_has_the_text_of_the_card(self):
        page = self.open()
        keys = list(page.evaluate(POPUP)["topics"])
        pointed = {k: self.point_at(page, k) for k in keys}
        self.away(page)
        self.select(page, "left")
        for k in keys:
            with self.subTest(k):
                page.click(f'#tree .n[data-k="{k}"]')
                self.assertEqual(pointed[k]["text"], page.text_content("#p-screen"))
                self.assertEqual(pointed[k]["tabs"], [], "the tabs come after a click")

    def positions(self, page):
        """For each topic, the pop-up while the reader points at it and after a click. The functions of the page open it: that is much quicker than the mouse."""
        return page.evaluate("""popup => { const now = eval(popup), topics = () => [...document.querySelectorAll('#tree .n')], out = {};
            for (const k of topics().map(g => g.dataset.k)) {
              topics().find(g => g.dataset.k === k).scrollIntoView({block: 'nearest', inline: 'center'});
              peek(k); const pointed = now(); shut();
              select(k, k); out[k] = [pointed, now()]; shut();
            }
            return out; }""", POPUP)

    def assert_good_position(self, now, key, size):
        """The pop-up is in the window, it is not too narrow, and it does not cover its topic."""
        x0, y0, x1, y1 = now["box"]
        self.assertTrue(now["open"] and 0 <= x0 and 0 <= y0 and x1 <= size[0] and y1 <= size[1], f"not in the window: {now['box']}")
        self.assertGreaterEqual(x1 - x0, 280)
        self.assertFalse(overlap(now["box"], now["topics"][key]["box"]), "the pop-up covers its topic")
        return x1 - x0, y1 - y0

    def test_the_position_of_the_pop_up(self):
        for name, flow in self.EXAMPLES:
            screens, arrows = (flow or template())["screens"], {(a, b) for a, b, *_ in (flow or template())["edges"]}
            for size in (LAPTOP, (1440, 790), (1512, 860), SCREEN, (1024, 768), PANE, (1280, 600)):
                for k, (pointed, clicked) in self.positions(self.open(size, flow=flow)).items():
                    with self.subTest(name, size=size, topic=k):
                        _, height = self.assert_good_position(pointed, k, size)
                        self.assertGreaterEqual(height, 240)
                        larger = self.assert_good_position(clicked, k, size)
                        self.assertGreaterEqual(larger[1], height, "the pop-up is not smaller after the click")
                        free = {other for other, topic in pointed["topics"].items() if not self.covers(pointed["box"], topic["circle"])}
                        if size[1] > 700:
                            self.assertLessEqual({other for other in screens if not screens[other].get("col")}, free, "the pop-up covers the primary path")
                        if size[1] > 700 and size[0] >= 1280:
                            self.assertLessEqual({b for a, b in arrows if a == k}, free, "the pop-up covers a topic that an arrow goes to")
                            self.assertTrue(larger[0] >= 440 and larger[1] >= 480, f"too small after the click: {larger}")

    def test_the_reader_goes_along_the_path_and_each_card_opens(self):
        # Slowly, in a straight line: the pop-up of one topic must not stop the mouse on its way to the next topic.
        for size in (LAPTOP, (1440, 790), PANE):
            for path in (["pdp", "cart", "auth", "ship", "pay", "conf"], ["conf", "pay", "ship", "cart", "pdp"]):
                with self.subTest(size=size, path=path[0]):
                    page = self.open(size)
                    self.point_at(page, path[0])
                    for k in path[1:]:
                        page.mouse.move(*page.evaluate(NODE, k), steps=12)
                        self.wait_for(page, k)

    def test_the_pop_up_stays_open_under_the_mouse_and_scrolls(self):
        page = self.open()
        for k in ("cart", "auth", "conf"):
            with self.subTest(k):
                now = self.point_at(page, k)
                page.mouse.move(*self.middle(now["box"]), steps=12)
                page.mouse.wheel(0, 300)
                page.wait_for_timeout(700)
                later = page.evaluate(POPUP)
                self.assertTrue(later["open"])
                self.assertEqual(later["title"], now["title"])
                self.assertGreater(later["down"], 200)
                page.mouse.wheel(0, 9000)
                page.wait_for_timeout(100)
                page.mouse.wheel(0, 900)  # at the end of the text: the page below does not move
                page.wait_for_timeout(100)
                self.assertEqual(page.evaluate("scrollY"), 0)

    def test_a_slow_mouse_gets_to_the_pop_up(self):
        for size, k in ((LAPTOP, "pdp"), (LAPTOP, "bank"), (PANE, "cart")):
            with self.subTest(size=size, topic=k):
                page = self.open(size)
                now = self.point_at(page, k)
                (x, y), (x0, y0, x1, y1) = self.middle(now["topics"][k]["circle"]), now["box"]
                to_x, to_y = min(max(x, x0 + 15), x1 - 15), min(max(y, y0 + 15), y1 - 15)  # the nearest part of the pop-up
                steps = round(((to_x - x) ** 2 + (to_y - y) ** 2) ** .5 / 4)
                for i in range(1, steps + 1):  # 4 px in 50 ms: more than a second for the way to the pop-up
                    page.mouse.move(x + (to_x - x) * i / steps, y + (to_y - y) * i / steps)
                    page.wait_for_timeout(50)
                page.wait_for_timeout(600)
                later = page.evaluate(POPUP)
                self.assertEqual((later["open"], later["title"]), (True, now["title"]))

    def test_the_pop_up_closes_when_the_mouse_goes_away(self):
        page = self.open()
        self.point_at(page, "cart")
        self.assertFalse(self.away(page)["open"])
        now = self.point_at(page, "cart")
        page.mouse.move(*self.middle(now["box"]), steps=5)
        self.assertFalse(self.away(page)["open"], "also from the pop-up")

    def test_escape_closes_the_pop_up_and_it_stays_closed(self):
        page = self.open()
        self.point_at(page, "cart")
        page.keyboard.press("Escape")
        self.assertFalse(page.evaluate(POPUP)["open"])
        x, y = page.evaluate(NODE, "cart")
        page.mouse.move(x + 4, y + 4, steps=4)  # the mouse is still on the same topic
        page.wait_for_timeout(500)
        self.assertFalse(page.evaluate(POPUP)["open"])

    def test_a_quick_movement_across_the_topics_opens_nothing(self):
        page = self.open()
        _, y = page.evaluate(NODE, "pdp")
        page.mouse.move(2, y)
        self.count_openings(page)
        page.mouse.move(LAPTOP[0] - 2, y, steps=25)
        page.wait_for_timeout(500)
        self.assertEqual(page.evaluate("openings"), 0)

    def test_the_pop_up_is_calm_under_a_mouse_that_does_not_move(self):
        for size, k in ((LAPTOP, "pdp"), (LAPTOP, "auth"), (PANE, "conf"), ((1280, 600), "bank")):
            with self.subTest(size=size, topic=k):
                page = self.open(size)
                self.count_openings(page)
                now = self.point_at(page, k)
                page.wait_for_timeout(900)
                self.assertEqual(page.evaluate("openings"), 1)
                self.assertEqual(page.evaluate(POPUP)["box"], now["box"])

    def test_a_path_that_plays_does_not_change_the_pop_up(self):
        page = self.open(reduced_motion="no-preference")
        page.click('[data-p="0"]')
        now = self.point_at(page, "auth")
        page.wait_for_timeout(2600)
        self.assertIn("cur", page.get_attribute('#tree .n[data-k="conf"]', "class"), "the path goes to its end")
        self.assertEqual(page.evaluate(POPUP)["title"], now["title"])

    def click(self, page, key):
        page.click(f'#tree .n[data-k="{key}"] .ring')
        return self.wait_for(page, key)

    def test_a_click_keeps_the_pop_up_open_and_shows_the_other_tabs(self):
        for size in (LAPTOP, PANE):
            with self.subTest(size=size):
                page = self.open(size)
                self.point_at(page, "cart")
                self.assertEqual(self.click(page, "cart")["tabs"], ["Journey", "Screen card", "All screens"])
                self.assertTrue(self.away(page)["open"], "the mouse is away, and the pop-up is open")
                for tab, title in (("journey", "Now on CHK-02 · Payment"), ("rules", "All screens"), ("screen", "CART-01 · Cart")):
                    page.click(f"#t-{tab}")
                    now = page.evaluate(POPUP)
                    self.assertEqual((now["open"], now["title"]), (True, title))
                self.assertTrue(self.away(page)["open"])

    def test_the_open_pop_up_closes(self):
        page = self.open()
        for how, close in {"Escape": lambda: page.keyboard.press("Escape"), "the close button": lambda: page.click("#shut"),
                           "the tree": lambda: page.mouse.click(LAPTOP[0] - 10, LAPTOP[1] - 60), "the title": lambda: page.click("h1"),
                           "an example path": lambda: page.click('[data-p="0"]')}.items():
            with self.subTest(how):
                self.point_at(page, "pay")
                self.click(page, "pay")
                close()
                self.assertFalse(page.evaluate(POPUP)["open"])
        self.assertIn("cur", page.get_attribute('#tree .n[data-k="conf"]', "class"), "the path button also does its path")

    def test_the_keyboard_opens_and_closes_the_pop_up(self):
        page = self.open()
        for key in ("Enter", " "):
            page.focus('#tree .n[data-k="cart"]')
            page.keyboard.press(key)
            now = self.wait_for(page, "cart")
            self.assertEqual(len(now["tabs"]), 3)
            self.assertEqual(page.evaluate("document.activeElement.textContent"), "CART-01 · Cart")
            page.keyboard.press("Escape")
            self.assertFalse(page.evaluate(POPUP)["open"])
            self.assertEqual(page.evaluate("document.activeElement.dataset.k"), "cart", "the focus goes back to the topic")

    def test_a_tap_opens_and_closes_the_pop_up(self):
        page = self.open((1024, 768), has_touch=True)
        page.tap('#tree .n[data-k="cart"] .ring')
        self.assertEqual(len(self.wait_for(page, "cart")["tabs"]), 3)
        page.touchscreen.tap(1010, 740)
        self.assertFalse(page.evaluate(POPUP)["open"])

    def test_a_platform_button_changes_the_text_of_the_open_pop_up(self):
        page = self.open()
        self.click(page, "cart")
        page.evaluate("document.querySelector('#p-screen').scrollTop = 400")
        for platform, field in (("android", "testTag"), ("ios", "accessibilityIdentifier")):
            page.click(f'[data-pl="{platform}"]')
            now = page.evaluate(POPUP)
            self.assertTrue(now["open"])
            self.assertIn(field, now["text"])
            self.assertEqual(now["down"], 400, "the text stays in its place")

    def test_a_click_in_the_pop_up_keeps_it_open_in_its_place(self):
        page = self.open()
        place = "(() => { const h = [...document.querySelectorAll('#p-screen h3')].find(h => h.textContent === 'Accessibility').getBoundingClientRect(); return [h.left + 5, h.top + 5]; })()"
        before = self.point_at(page, "ship")
        page.mouse.move(*self.middle(before["box"]), steps=6)
        page.mouse.wheel(0, 260)
        page.wait_for_function("document.querySelector('#p-screen').scrollTop > 200")
        page.wait_for_timeout(100)
        x, y = page.evaluate(place)
        page.mouse.click(x, y)
        now = page.evaluate(POPUP)
        self.assertEqual(len(now["tabs"]), 3)
        self.assertEqual(now["box"], before["box"])
        self.assertAlmostEqual(page.evaluate(place)[1], y, delta=1.5, msg="the text does not move under the mouse")
        self.assertTrue(self.away(page)["open"])
        self.assertIn("sel", page.get_attribute('#tree .n[data-k="ship"]', "class"))

    def test_a_button_in_the_pop_up_operates_at_the_first_click(self):
        page = self.open()
        self.point_at(page, "ship")
        page.click("#p-screen [data-http]")
        self.assertGreater(page.locator("#p-screen details.http[open]").count(), 0)
        now = self.away(page)
        self.assertEqual((now["open"], now["title"]), (True, "CHK-01 · Shipping"))

    def test_links_and_steps_change_the_text_and_not_the_position(self):
        page = self.open()
        box = self.click(page, "ship")["box"]
        page.click('#p-screen .go[data-go="pay"]')
        now = self.wait_for(page, "pay")
        self.assertEqual((now["box"], now["down"]), (box, 0))
        self.assertIn("sel", page.get_attribute('#tree .n[data-k="pay"]', "class"))
        page.click("#t-journey")
        page.click("#reset")
        self.assertEqual(page.evaluate(POPUP)["title"], "Now on PDP-01 · Product page")
        page.click("#p-journey .ch:has-text('CART-01')")
        now = page.evaluate(POPUP)
        self.assertEqual((now["open"], now["title"], now["box"]), (True, "Now on CART-01 · Cart", box))
        self.assertIn("cur", page.get_attribute('#tree .n[data-k="cart"]', "class"))

    def test_the_open_pop_up_goes_to_a_different_topic_only_after_a_click(self):
        page = self.open()
        box = self.click(page, "cart")["box"]
        page.hover('#tree .n[data-k="pdp"] .ring')
        page.wait_for_timeout(500)
        self.assertEqual(page.evaluate(POPUP)["title"], "CART-01 · Cart")
        now = self.click(page, "pdp")
        self.assertNotEqual(now["box"], box)
        self.assertEqual(len(now["tabs"]), 3)

    def test_nothing_opens_when_the_pop_up_closes_above_a_topic(self):
        page = self.open()
        now = self.click(page, "cart")
        below = next(k for k, t in now["topics"].items() if self.covers(now["box"], t["circle"]))
        page.mouse.move(*self.middle(now["topics"][below]["circle"]))
        page.keyboard.press("Escape")
        page.wait_for_timeout(500)
        self.assertFalse(page.evaluate(POPUP)["open"])

    def test_what_changed_opens_the_changes_in_the_pop_up(self):
        for size in (LAPTOP, PANE):
            with self.subTest(size=size):
                page = self.open(size)
                page.click("#whatnew")
                now = page.evaluate(POPUP)
                self.assertEqual((now["open"], now["title"], len(now["tabs"])), (True, "All screens", 3))
                self.assertEqual(page.evaluate("document.activeElement.id"), "changelog")
                x0, y0, x1, y1 = page.evaluate("(() => { const r = document.querySelector('#changelog').getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; })()")
                self.assertTrue(now["box"][1] <= y0 and y1 <= now["box"][3], "the reader sees the title of the list")
                page.keyboard.press("Escape")
                self.assertEqual(page.evaluate("document.activeElement.id"), "whatnew")

    def test_escape_closes_the_image_before_the_pop_up(self):
        flow = template()
        flow["screens"]["cart"]["images"] = [{"src": "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7", "alt": "Cart"}]
        page = self.open(flow=flow)
        self.click(page, "cart")
        page.evaluate("document.querySelector('#p-screen .zoom').click()")
        self.assertTrue(page.is_visible("#lb"))
        page.click("#lb-t")
        page.keyboard.press("Escape")
        self.assertFalse(page.is_visible("#lb"))
        self.assertTrue(page.evaluate(POPUP)["open"])
        page.keyboard.press("Escape")
        self.assertFalse(page.evaluate(POPUP)["open"])

    def test_a_different_layout_puts_the_text_back(self):
        page = self.open()
        self.click(page, "cart")
        page.click("#t-rules")
        now = self.select(page, "left")
        self.assertLess(now["tree"]["right"], now["text"]["left"])
        self.assertEqual(page.evaluate(POPUP)["title"], "All screens")
        self.assertFalse(page.is_visible("#shut"))
        self.assertIsNone(self.select(page, "tree")["text"])
        self.assertFalse(page.evaluate(POPUP)["open"])

    def test_a_narrow_window_puts_the_text_back(self):
        page = self.open()
        self.click(page, "cart")
        page.set_viewport_size({"width": PHONE[0], "height": PHONE[1]})
        page.wait_for_function("document.querySelector('#panel').getBoundingClientRect().top > document.querySelector('.treebox').getBoundingClientRect().bottom")
        self.assertEqual(page.evaluate(POPUP)["title"], "CART-01 · Cart")
        self.assertLessEqual(page.evaluate(LOOK)["sideways"], 0)
        page.set_viewport_size({"width": LAPTOP[0], "height": LAPTOP[1]})
        page.wait_for_function("!document.querySelector('#panel').getClientRects().length")

    def test_the_open_pop_up_stays_in_a_smaller_window(self):
        page = self.open(SCREEN)
        self.click(page, "conf")
        page.set_viewport_size({"width": 1100, "height": 700})
        page.wait_for_function("(() => { const r = document.querySelector('#panel').getBoundingClientRect(); return r.right <= innerWidth && r.bottom <= innerHeight; })()")
        now = page.evaluate(POPUP)
        self.assertFalse(overlap(now["box"], now["topics"]["conf"]["box"]))

    def test_a_click_on_a_topic_does_not_change_the_layout_of_the_reader(self):
        page = self.open()
        self.click(page, "cart")
        self.assertIsNone(page.evaluate("localStorage.getItem('flow-tree-layout')"))
        self.assertEqual(page.evaluate(LOOK)["pressed"], ["tree"])

    def test_the_other_layouts_have_no_pop_up(self):
        page = self.open()
        for layout in WITH_BOTH:
            with self.subTest(layout):
                size = {k: v for k, v in self.select(page, layout)["text"].items() if k not in ("top", "bottom")}
                title = page.evaluate(POPUP)["title"]
                page.hover('#tree .n[data-k="auth"] .ring')
                page.wait_for_timeout(400)
                self.assertEqual({k: page.evaluate(LOOK)["text"][k] for k in size}, size)
                self.assertEqual(page.evaluate(POPUP)["title"], title)


if __name__ == "__main__":
    unittest.main()
