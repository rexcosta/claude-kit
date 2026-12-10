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
# The pop-up of Tree only: whether the reader sees it, its box, its title and its tabs; and each topic with its box and its circle.
# The pop-up of a line has no tab panel: then the title and the text are empty.
POPUP = """() => {
  const p = document.querySelector('#panel'), seen = e => e.getClientRects().length > 0, box = e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; };
  const part = p.querySelector('[role=tabpanel]:not([hidden])');
  return {open: seen(p) && getComputedStyle(p).position === 'fixed', box: box(p), title: part ? part.querySelector('h2').textContent : '', text: part ? part.textContent : '', down: part ? part.scrollTop : 0,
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
    LAUNCH = {}  # the options of the browser

    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.addClassCleanup(cls.playwright.stop)
        try:
            cls.browser = cls.playwright.chromium.launch(**cls.LAUNCH)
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

    def about(self, page):
        """Open the panel of the ⓘ button, if it is closed."""
        if not page.evaluate("document.querySelector('#about-panel')?.matches(':popover-open') || false"):
            page.click("#about")

    def select(self, page, layout):
        """Select a layout in the panel of the ⓘ button. Then close the panel, as the reader does before they go on."""
        page.evaluate("scrollTo(0, 0)")
        self.about(page)
        page.click(f'#lay [data-lay="{layout}"]')
        page.evaluate("(p => p.matches(':popover-open') && p.hidePopover())(document.querySelector('#about-panel'))")
        return page.evaluate(LOOK)

    # The pop-up of Tree only, for the tests of the screens and of the lines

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
            return p.getClientRects().length && p.querySelector('[role=tabpanel]:not([hidden]) h2')?.textContent.startsWith(`${s.id} · ${s.name}`); }""", arg=key)
        return page.evaluate(POPUP)

    def away(self, page, look=POPUP):
        """Move the mouse to an empty part of the page, and wait longer than the pop-up waits."""
        page.mouse.move(page.viewport_size["width"] - 4, 4)
        page.wait_for_timeout(600)
        return page.evaluate(look)

    def count_openings(self, page):
        page.evaluate("""() => { if (window.watch) watch.disconnect(); window.openings = 0; let was = false; const p = document.querySelector('#panel');
            window.watch = new MutationObserver(() => { const now = p.getClientRects().length > 0; if (now && !was) openings++; was = now; }); watch.observe(p, {attributes: true}); }""")

    def click(self, page, key):
        page.click(f'#tree .n[data-k="{key}"] .ring')
        return self.wait_for(page, key)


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
        page = self.open((1280, 340))  # lower than the header line, the smallest tree and the rows above and below it
        fig = page.evaluate("(() => { const f = document.querySelector('#fig'); return [f.scrollHeight, f.clientHeight]; })()")
        self.assertEqual(*fig, "the tree is not cut off")
        self.assertGreater(page.evaluate("document.documentElement.scrollHeight"), 340)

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
            self.about(page)
            places.append(page.evaluate("[...document.querySelectorAll('#about, #lay button')].map(b => Math.round(b.getBoundingClientRect().left * 10) / 10)"))
        self.assertEqual(len(places[0]), 7)
        self.assertEqual(places, [places[0]] * len(ALL))

    def test_the_tree_does_not_cover_the_header(self):
        # Also its shadow, which a click goes through: compare the pixels of the ⓘ button in the header line.
        for size in (LAPTOP, PANE):
            page = self.open(size)
            pictures = {}
            for layout in ALL:
                self.select(page, layout)
                pictures[layout] = page.locator("#about").screenshot()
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
        page.set_viewport_size({"width": LAPTOP[0], "height": 560})  # here, the height of the window limits the tree
        page.wait_for_timeout(150)
        low = page.evaluate(ring)
        page.set_viewport_size({"width": LAPTOP[0], "height": 1100})
        page.wait_for_function(f"{ring} > {low} * 1.1", timeout=2000)  # a higher window: a larger tree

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
        self.about(page)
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
                self.about(page)
                page.click("#whatnew")
                now = page.evaluate(POPUP)
                self.assertEqual((now["open"], now["title"], len(now["tabs"])), (True, "All screens", 3))
                self.assertFalse(page.evaluate("document.querySelector('#about-panel').matches(':popover-open')"), "the ⓘ panel closes")
                self.assertEqual(page.evaluate("document.activeElement.id"), "changelog")
                x0, y0, x1, y1 = page.evaluate("(() => { const r = document.querySelector('#changelog').getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; })()")
                self.assertTrue(now["box"][1] <= y0 and y1 <= now["box"][3], "the reader sees the title of the list")
                page.keyboard.press("Escape")
                self.assertEqual(page.evaluate("document.activeElement.id"), "about")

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


# The text of the card of a line, as the page makes it
CARD_OF_LINE = "key => { const d = document.createElement('div'); d.innerHTML = lineCard(key); return d.textContent; }"


class LineCardTest(PageTest):
    """The card of a line: the steps that go along it, from the data of the screens."""

    def card(self, page, key):
        return page.evaluate(CARD_OF_LINE, key)

    def test_the_card_of_a_line_has_its_steps(self):
        text = self.card(self.open(), "auth|ship")
        for part in ("AUTH-01 Sign in → CHK-01 Shipping", "Detour", "2 steps", "Tap “Sign in”", "[email and password filled]",
                     "auth_sign_in_button", "POST /auth/sessions", "200", "Event user_signed_in",
                     "Saves the session token (device) and moves the guest cart to the account (DB)", "Tap “Continue as guest”",
                     "[valid email]", "auth_guest_button", "PATCH /checkouts/{id}", "Event guest_checkout_chosen",
                     "Used in the example path “Guest + bank check”"):
            self.assertIn(part, text)
        self.assertEqual(text.count("Used in the example path"), 1, "auth-in is in no example path")

    def test_the_card_of_a_line_back_to_fix(self):
        text = self.card(self.open(), "cart|pay")
        for part in ("CHK-02 Payment → CART-01 Cart", "Back to fix", "1 step", "Tap “Pay”", "[card details valid]", "pay_submit_button", "409",
                     "An item sold out: back to the cart with a banner", "Event checkout_blocked {reason}",
                     "Focus → Changes banner cart_changes_banner", "Used in the example path “Sold out”"):
            self.assertIn(part, text)
        self.assertNotIn("1 steps", text)

    def test_two_opposite_lines_have_one_card_with_a_part_for_each_direction(self):
        page = self.open()
        text = self.card(page, "bank|pay")
        for part in ("CHK-02 Payment ⇄ CHK-03 Bank check", "3 steps", "202", "The bank wants a check", "Bank rejects",
                     "Shows “Your bank couldn’t confirm this payment”", "Tap “Cancel”", "bank_cancel_button", "No error shown"):
            self.assertIn(part, text)
        parts = page.evaluate("key => { const d = document.createElement('div'); d.innerHTML = lineCard(key); return [...d.querySelectorAll('h3')].map(h => h.textContent); }", "bank|pay")
        self.assertEqual(parts, ["CHK-02 Payment → CHK-03 Bank checkDetour", "CHK-03 Bank check → CHK-02 PaymentBack to fix"])

    def test_the_card_of_a_line_has_the_ids_of_the_selected_platform(self):
        flow = template()
        next(e for e in flow["screens"]["auth"]["elements"] if e["aid"] == "auth_sign_in_button")["ids"] = {"android": "signInButton"}
        page = self.open(flow=flow)
        self.assertIn("auth_sign_in_button", self.card(page, "auth|ship"))
        page.click('[data-pl="android"]')
        text = self.card(page, "auth|ship")
        self.assertIn("signInButton", text)
        self.assertNotIn("auth_sign_in_button", text)

    def test_a_line_that_no_exit_takes_says_so(self):
        flow = template()
        flow["edges"].append(["pdp", "conf", "d", "right"])
        text = self.card(self.open(flow=flow), "conf|pdp")
        self.assertIn("No exit of PDP-01 goes to CONF-01.", text)
        self.assertIn("0 steps", text)


# The pop-up of a line: whether the reader sees it, its line, its box, its title, its text, its tabs, the close button, the
# hint, the lines and the screens with the open mark, and the circle of each screen
LINE_POPUP = """() => {
  const p = document.querySelector('#panel'), c = document.querySelector('#p-line'), seen = e => !!e && e.getClientRects().length > 0;
  const box = e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; }, hint = p.querySelector('.hint');
  return {open: seen(p) && getComputedStyle(p).position === 'fixed', line: seen(c) ? c.dataset.line : '', box: box(p),
    title: seen(c) ? c.querySelector('h2').textContent : '', text: seen(c) ? c.textContent : '',
    tabs: [...p.querySelectorAll('[role=tab]')].filter(seen).map(t => t.textContent), shut: seen(document.querySelector('#shut')),
    hint: seen(hint) ? hint.innerText : '', lit: [...document.querySelectorAll('#tree .hit.open')].map(h => h.dataset.line),
    nodes: [...document.querySelectorAll('#tree .n.open')].map(g => g.dataset.k),
    circles: Object.fromEntries([...document.querySelectorAll('#tree .n')].map(g => [g.dataset.k, box(g.querySelector('.ring'))]))};
}"""


def line_keys(flow):
    """The key of each line of the tree, in the order of the edges: the keys of its two screens, sorted, with "|" between them."""
    return list(dict.fromkeys("|".join(sorted(e[:2])) for e in flow["edges"]))


# A point of a line, [x, y] in the window, where the hover area of the line is the top element: the middle of each part first,
# then points nearer to the ends. part selects one of the two parts of two opposite lines. null if all the points are covered.
LINE = """([key, part]) => { const parts = [...document.querySelectorAll(`#tree .hit[data-line="${key}"]`)].filter((p, i) => part == null || i === part);
  if (parts.length) parts[0].scrollIntoView({block: 'nearest', inline: 'center'});
  for (const t of [.5, .4, .6, .3, .7, .2, .8, .1, .9]) for (const p of parts) {
    const q = p.getPointAtLength(p.getTotalLength() * t).matrixTransform(p.getScreenCTM()), hit = document.elementFromPoint(q.x, q.y)?.closest('#tree .hit');
    if (hit && hit.dataset.line === key) return [q.x, q.y];
  }
  return null; }"""


class LinePopupTest(PageTest):
    """The pop-up of a line in Tree only: the card of the line, when the mouse stops on the line or the reader clicks it."""

    def point_at_line(self, page, key, part=None):
        """Move the mouse from an empty part of the page to the line, stop it there, and wait for the card of the line."""
        page.mouse.move(page.viewport_size["width"] - 4, 4)
        page.keyboard.press("Escape")
        at = page.evaluate(LINE, [key, part])
        self.assertIsNotNone(at, f"screens and labels cover all the line {key}")
        page.mouse.move(*at, steps=5)
        return dict(self.wait_for_line(page, key), at=at)

    def wait_for_line(self, page, key):
        page.wait_for_function("k => { const c = document.querySelector('#p-line'); return !!c && c.getClientRects().length > 0 && c.dataset.line === k; }", arg=key)
        return page.evaluate(LINE_POPUP)

    def test_a_line_opens_its_card_when_the_mouse_stops_on_it(self):
        now = self.point_at_line(self.open(), "auth|ship")
        self.assertTrue(now["open"])
        self.assertTrue(now["title"].startswith("AUTH-01 Sign in → CHK-01 Shipping"))
        self.assertEqual((now["tabs"], now["shut"], now["hint"]), ([], False, "Click to keep this open"))
        self.assertEqual((now["lit"], now["nodes"]), (["auth|ship"], []))

    def test_each_line_opens_its_card(self):
        for name, flow in (("template", None), ("signup", signup())):
            page = self.open(flow=flow)
            for key in line_keys(flow or template()):
                with self.subTest(name, line=key):
                    self.assertEqual(self.point_at_line(page, key)["line"], key)

    def test_two_opposite_lines_open_one_card(self):
        page = self.open()
        for part in (0, 1):
            with self.subTest(part=part):
                now = self.point_at_line(page, "bank|pay", part)
                self.assertTrue(now["title"].startswith("CHK-02 Payment ⇄ CHK-03 Bank check"))
                self.assertEqual(now["lit"], ["bank|pay", "bank|pay"])

    def test_a_mouse_that_goes_across_a_line_opens_nothing(self):
        page = self.open()
        x, y = page.evaluate(LINE, ["cart|pdp", None])
        page.mouse.move(x, y - 24)
        self.count_openings(page)
        for i in range(1, 13):  # 4 px each 50 ms, across the line
            page.mouse.move(x, y - 24 + 4 * i)
            page.wait_for_timeout(50)
        page.wait_for_timeout(400)
        self.assertEqual(page.evaluate("openings"), 0)

    def test_a_slow_mouse_goes_across_lines_to_the_pop_up_of_a_screen(self):
        crossed = 0
        for size in (LAPTOP, PANE):
            for k in ("pdp", "cart", "auth", "ship", "pay", "bank", "conf"):
                with self.subTest(size=size, screen=k):
                    page = self.open(size)
                    now = self.point_at(page, k)
                    (x, y), (x0, y0, x1, y1) = self.middle(now["topics"][k]["circle"]), now["box"]
                    to_x, to_y = min(max(x, x0 + 15), x1 - 15), min(max(y, y0 + 15), y1 - 15)
                    steps = round(((to_x - x) ** 2 + (to_y - y) ** 2) ** .5 / 4)
                    way = [(x + (to_x - x) * i / steps, y + (to_y - y) * i / steps) for i in range(1, steps + 1)]
                    if not page.evaluate("way => way.some(([x, y]) => document.elementFromPoint(x, y)?.closest('#tree .hit'))", way):
                        continue
                    crossed += 1
                    for point in way:  # 4 px each 50 ms
                        page.mouse.move(*point)
                        page.wait_for_timeout(50)
                    page.wait_for_timeout(600)
                    self.assertEqual(page.evaluate(POPUP)["title"], now["title"])
        self.assertGreater(crossed, 0, "no way to a pop-up goes across a line: the test examines nothing")

    def test_the_line_pop_up_closes_when_the_mouse_goes_away(self):
        page = self.open()
        self.point_at_line(page, "auth|ship")
        self.assertFalse(self.away(page, LINE_POPUP)["open"])
        now = self.point_at_line(page, "auth|ship")
        page.mouse.move(*self.middle(now["box"]), steps=5)
        self.assertFalse(self.away(page, LINE_POPUP)["open"], "also from the pop-up")

    def test_escape_closes_the_line_pop_up_and_it_stays_closed(self):
        page = self.open()
        x, y = self.point_at_line(page, "auth|ship")["at"]
        page.keyboard.press("Escape")
        page.mouse.move(x + 2, y + 1, steps=3)  # still on the line
        page.wait_for_timeout(500)
        now = page.evaluate(LINE_POPUP)
        self.assertEqual((now["open"], now["lit"]), (False, []))

    def test_a_path_that_plays_does_not_change_the_line_pop_up(self):
        page = self.open(reduced_motion="no-preference")
        page.click('[data-p="0"]')
        self.point_at_line(page, "auth|ship")
        page.wait_for_timeout(300)  # the pop-up comes 6 px from below in 0.14 s
        now = page.evaluate(LINE_POPUP)
        page.wait_for_timeout(2600)
        later = page.evaluate(LINE_POPUP)
        self.assertEqual((later["line"], later["box"]), ("auth|ship", now["box"]))

    def test_nothing_opens_when_the_pop_up_closes_above_a_line(self):
        page = self.open()
        now = self.click(page, "cart")
        under = page.evaluate("""([x0, y0, x1, y1]) => { for (const p of document.querySelectorAll('#tree .hit')) for (let i = 0; i <= 40; i++) {
            const q = p.getPointAtLength(p.getTotalLength() * i / 40).matrixTransform(p.getScreenCTM());
            if (q.x > x0 + 4 && q.x < x1 - 4 && q.y > y0 + 4 && q.y < y1 - 4) return [q.x, q.y]; } return null; }""", now["box"])
        self.assertIsNotNone(under, "no line is below the pop-up: the test examines nothing")
        page.mouse.move(*under)
        page.keyboard.press("Escape")
        page.wait_for_timeout(500)
        self.assertFalse(page.evaluate(LINE_POPUP)["open"])

    def test_the_position_of_the_line_pop_up(self):
        for name, flow in (("template", None), ("signup", signup()), ("long path", long_path())):
            screens = (flow or template())["screens"]
            for size in (LAPTOP, (1440, 790), SCREEN, (1024, 768), PANE, (1280, 600)):
                page = self.open(size, flow=flow)
                for key in line_keys(flow or template()):
                    with self.subTest(name, size=size, line=key):
                        x, y = page.evaluate(LINE, [key, None])
                        now = page.evaluate("([key, x, y, look]) => { peekLine(key, x, y); const now = eval(look)(); shut(); return now; }", [key, x, y, LINE_POPUP])
                        x0, y0, x1, y1 = now["box"]
                        self.assertTrue(now["open"] and 0 <= x0 and 0 <= y0 and x1 <= size[0] and y1 <= size[1], f"not in the window: {now['box']}")
                        self.assertGreaterEqual(x1 - x0, 280)
                        self.assertFalse(overlap(now["box"], [x - 12, y - 12, x + 12, y + 12]), "the pop-up covers the place of the mouse")
                        if size[1] > 700:
                            self.assertEqual([k for k in screens if not screens[k].get("col") and self.covers(now["box"], now["circles"][k])], [],
                                             "the pop-up covers the primary path")

    def test_a_long_line_card_scrolls_in_the_pop_up(self):
        flow = template()
        flow["screens"]["pdp"]["exits"].append({"act": "Wait", "out": [{"id": f"pdp-wait{i}", "to": "cart", "note": "Shows the cart after a long wait. " * 6} for i in range(12)]})
        page = self.open(flow=flow)
        now = self.point_at_line(page, "cart|pdp")
        page.mouse.move(*self.middle(now["box"]), steps=8)
        page.mouse.wheel(0, 400)
        page.wait_for_timeout(300)
        self.assertGreater(page.evaluate("document.querySelector('#p-line').scrollTop"), 100)
        self.assertEqual(page.evaluate("scrollY"), 0)
        self.assertTrue(page.evaluate(LINE_POPUP)["open"])

    def test_moving_along_a_line_onto_a_screen_opens_the_screen_card(self):
        page = self.open()
        self.point_at_line(page, "cart|pdp")
        page.mouse.move(*page.evaluate(NODE, "cart"), steps=10)
        self.wait_for(page, "cart")
        self.assertEqual(page.evaluate(LINE_POPUP)["lit"], [])

    def test_the_about_panel_closes_when_a_line_pop_up_opens(self):
        page = self.open()
        x, y = page.evaluate(LINE, ["auth|ship", None])
        self.about(page)
        page.mouse.move(x, y, steps=5)
        self.wait_for_line(page, "auth|ship")
        self.assertFalse(page.evaluate("document.querySelector('#about-panel').matches(':popover-open')"))

    def test_a_double_click_in_the_line_pop_up_selects_an_id_and_keeps_it_open(self):
        page = self.open()
        before = self.point_at_line(page, "auth|ship")
        page.mouse.move(*self.middle(before["box"]), steps=6)
        page.dblclick("#p-line code.aid")
        self.assertEqual(page.evaluate("getSelection().toString().trim()"), "auth_sign_in_button")
        now = page.evaluate(LINE_POPUP)
        self.assertEqual((now["shut"], now["box"]), (True, before["box"]))
        self.assertTrue(self.away(page, LINE_POPUP)["open"])

    def click_line(self, page, key):
        """Click a line without pointing at it first, and wait for its card."""
        page.mouse.move(page.viewport_size["width"] - 4, 4)
        at = page.evaluate(LINE, [key, None])
        page.mouse.click(*at)
        return dict(self.wait_for_line(page, key), at=at)

    def test_a_click_keeps_the_line_pop_up_open_in_its_place(self):
        page = self.open()
        before = self.point_at_line(page, "auth|ship")
        page.mouse.click(*before["at"])
        now = page.evaluate(LINE_POPUP)
        self.assertEqual((now["open"], now["line"], now["shut"], now["tabs"], now["hint"], now["box"]), (True, "auth|ship", True, [], "", before["box"]))
        self.assertTrue(self.away(page, LINE_POPUP)["open"], "the mouse is away, and the pop-up is open")

    def test_a_click_opens_a_line_without_pointing_first(self):
        page = self.open()
        now = self.click_line(page, "cart|pay")
        self.assertEqual((now["open"], now["shut"]), (True, True))
        self.assertTrue(self.away(page, LINE_POPUP)["open"])

    def test_a_tap_opens_and_closes_the_line_pop_up(self):
        page = self.open((1024, 768), has_touch=True)
        page.touchscreen.tap(*page.evaluate(LINE, ["auth|ship", None]))
        now = self.wait_for_line(page, "auth|ship")
        self.assertTrue(now["shut"])
        x0, _, x1, _ = now["box"]
        page.touchscreen.tap(12 if x0 > 1024 - x1 else 1012, 740)  # far beside the pop-up: the browser moves a tap near it into it
        self.assertFalse(page.evaluate(LINE_POPUP)["open"])

    def test_a_screen_in_the_line_pop_up_opens_its_card(self):
        page = self.open()
        self.click_line(page, "auth|ship")
        page.click('#p-line .go[data-go="ship"]')
        self.assertEqual(self.wait_for(page, "ship")["tabs"], ["Journey", "Screen card", "All screens"])
        self.assertIn("sel", page.get_attribute('#tree .n[data-k="ship"]', "class"))
        self.assertEqual(page.evaluate(LINE_POPUP)["lit"], [])

    def test_the_open_line_pop_up_closes(self):
        page = self.open()
        for how, close in {"Escape": lambda: page.keyboard.press("Escape"), "the close button": lambda: page.click("#shut"),
                           "the tree": lambda: page.mouse.click(LAPTOP[0] - 10, LAPTOP[1] - 60), "the title": lambda: page.click("h1")}.items():
            with self.subTest(how):
                self.click_line(page, "auth|ship")
                close()
                now = page.evaluate(LINE_POPUP)
                self.assertEqual((now["open"], now["lit"]), (False, []))

    def test_escape_puts_the_focus_on_a_screen_of_the_line(self):
        page = self.open()
        self.click_line(page, "auth|ship")
        self.assertTrue(page.evaluate("!!document.activeElement.closest('#p-line')"), "the focus is on the card")
        page.keyboard.press("Escape")
        self.assertEqual(page.evaluate("document.activeElement.dataset.k"), "auth")

    def test_a_platform_button_changes_the_ids_in_the_open_line_pop_up(self):
        flow = template()
        next(e for e in flow["screens"]["auth"]["elements"] if e["aid"] == "auth_sign_in_button")["ids"] = {"android": "signInButton"}
        page = self.open(flow=flow)
        box = self.click_line(page, "auth|ship")["box"]
        page.click('[data-pl="android"]')
        now = page.evaluate(LINE_POPUP)
        self.assertEqual((now["open"], now["box"]), (True, box))
        self.assertIn("signInButton", now["text"])

    def test_a_click_on_a_line_replaces_an_open_screen_pop_up(self):
        page = self.open()
        self.click(page, "pdp")
        key, at = next((k, p) for k in line_keys(template()) for p in [page.evaluate(LINE, [k, None])] if p)
        page.mouse.click(*at)
        self.assertTrue(self.wait_for_line(page, key)["shut"])

    def test_the_line_pop_up_follows_its_line_when_the_window_changes(self):
        page = self.open()
        self.click_line(page, "auth|ship")
        page.set_viewport_size({"width": 1024, "height": 768})
        page.wait_for_timeout(300)
        now = page.evaluate(LINE_POPUP)
        x0, y0, x1, y1 = now["box"]
        self.assertTrue(now["open"] and 0 <= x0 and 0 <= y0 and x1 <= 1024 and y1 <= 768, f"not in the window: {now['box']}")
        self.assertLessEqual(x1 - x0, 520, "a line pop-up does not get the size of an open screen card")
        self.assertEqual(now["lit"], ["auth|ship"])

    def test_the_hover_area_is_wider_than_the_line(self):
        beside = self.open().evaluate("""key => { const p = document.querySelector(`#tree .hit[data-line="${key}"]`), L = p.getTotalLength(), m = p.getScreenCTM();
            const a = p.getPointAtLength(L / 2).matrixTransform(m), b = p.getPointAtLength(L / 2 + 1).matrixTransform(m), d = Math.hypot(b.x - a.x, b.y - a.y);
            return [-5, 5].map(s => { const h = document.elementFromPoint(a.x - (b.y - a.y) / d * s, a.y + (b.x - a.x) / d * s)?.closest('#tree .hit');
              return h ? h.dataset.line : ''; }); }""", "cart|pdp")
        self.assertEqual(beside, ["cart|pdp", "cart|pdp"], "5 px beside the line, the mouse is on its hover area")

    def test_the_screens_are_above_the_lines(self):
        for flow in (None, signup()):
            page = self.open(flow=flow)
            owners = page.evaluate("""() => [...document.querySelectorAll('#tree .n')].map(g => { const r = g.querySelector('.ring').getBoundingClientRect(),
                x = r.left + r.width / 2, y = r.top + r.height / 2, d = r.width / 2 - 3;
                return [g.dataset.k, [[x, y], [x - d, y], [x + d, y], [x, y - d], [x, y + d]].map(([px, py]) => document.elementFromPoint(px, py)?.closest('#tree .n')?.dataset.k || '')]; })""")
            for k, at in owners:
                self.assertEqual(at, [k] * 5, f"a hover area is above the screen {k}")

    def test_lines_have_no_hover_area_in_the_other_layouts(self):
        page = self.open()
        for layout in ("left", "top"):
            with self.subTest(layout):
                self.select(page, layout)
                self.assertEqual(page.locator("#tree .hit").count(), 0)
                x, y = page.evaluate("() => { const p = document.querySelector('#tree .e'), q = p.getPointAtLength(p.getTotalLength() / 2).matrixTransform(p.getScreenCTM()); return [q.x, q.y]; }")
                page.mouse.move(x, y, steps=5)
                page.wait_for_timeout(400)
                self.assertFalse(page.evaluate(LINE_POPUP)["open"])

    def test_a_flow_without_lines_has_no_hover_areas(self):
        flow = {"start": "a", "platforms": ["web"], "edges": [], "screens": {"a": {"id": "A-01", "name": "Only screen", "short": "Only",
                "icon": "tag", "kind": "goal", "col": 0, "row": 0, "enter": {}, "exits": []}}}
        self.assertEqual(self.open(flow=flow).locator("#tree .hit").count(), 0)


# The opacity of each screen, each line and each walked line, and whether the tree fades
FADE = """() => ({fade: document.querySelector('#tree').classList.contains('fade'),
  screens: Object.fromEntries([...document.querySelectorAll('#tree .n')].map(g => [g.dataset.k, getComputedStyle(g).opacity])),
  lines: [...document.querySelectorAll('#tree .e')].map(p => getComputedStyle(p).opacity),
  walked: [...document.querySelectorAll('#tree path.on')].map(p => getComputedStyle(p).opacity)})"""


class PathFadeTest(PageTest):
    """After a click on an example path button, the screens and the lines that the path has not reached fade."""
    OFF_PATH = {"auth", "bank"}  # the example path "Signed in" does not go to these screens

    def try_path(self, page, i=0):
        page.click(f'[data-p="{i}"]')
        return page.evaluate(FADE)

    def assert_faded(self, now, faded):
        self.assertTrue(now["fade"])
        self.assertEqual({k for k, v in now["screens"].items() if v == "0.65"}, faded)
        self.assertEqual({v for k, v in now["screens"].items() if k not in faded}, {"1"})

    def test_the_first_view_has_no_fade(self):
        page = self.open()
        self.assertEqual(page.get_attribute('[data-p="1"]', "aria-pressed"), "true", "the first view shows an example path")
        now = page.evaluate(FADE)
        self.assertFalse(now["fade"])
        self.assertEqual(set(now["screens"].values()), {"1"})
        self.assertNotIn("0.65", now["lines"])  # the lines back to fix have .75 without a fade

    def test_a_path_button_fades_the_screens_and_lines_off_the_path(self):
        now = self.try_path(self.open())
        self.assert_faded(now, self.OFF_PATH)
        self.assertEqual(set(now["lines"]), {"0.65"})
        self.assertEqual(set(now["walked"]), {"1"})

    def test_the_phone_fades_too(self):
        self.assert_faded(self.try_path(self.open(PHONE)), self.OFF_PATH)

    def test_a_faded_label_keeps_a_contrast_of_4_5(self):
        page = self.open()
        self.try_path(page)
        fill, opacity, ground = page.evaluate("""() => [getComputedStyle(document.querySelector('#tree .n[data-k="auth"] text')).fill,
            getComputedStyle(document.querySelector('#tree .n[data-k="auth"]')).opacity, getComputedStyle(document.querySelector('.treebox')).backgroundColor]""")
        self.assertEqual(opacity, "0.65", "the label of a screen off the path fades")
        rgb = lambda s: [float(v) for v in re.findall(r"[\d.]+", s)[:3]]
        lin = lambda c: c / 3294.6 if c <= 10.31475 else ((c / 255 + 0.055) / 1.055) ** 2.4
        lum = lambda c: 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2])
        mix = [float(opacity) * f + (1 - float(opacity)) * g for f, g in zip(rgb(fill), rgb(ground))]
        self.assertGreaterEqual((lum(mix) + 0.05) / (lum(rgb(ground)) + 0.05), 4.5)

    def test_screens_come_to_full_when_the_path_reaches_them(self):
        page = self.open(reduced_motion="no-preference")
        page.click('[data-p="0"]')
        page.wait_for_timeout(600)  # the path reaches conf at its fifth step, after about 2 s
        now = page.evaluate(FADE)
        self.assertEqual((now["fade"], now["screens"]["pdp"], now["screens"]["conf"]), (True, "1", "0.65"))
        page.wait_for_timeout(2400)
        self.assert_faded(page.evaluate(FADE), self.OFF_PATH)

    def test_the_fade_stays_after_undo(self):
        page = self.open()
        self.select(page, "left")
        self.try_path(page)
        page.click("#undo")
        self.assertEqual(page.get_attribute('[data-p="0"]', "aria-pressed"), "true")
        self.assert_faded(page.evaluate(FADE), self.OFF_PATH | {"conf"})

    def test_the_fade_stops_when_the_path_button_is_no_longer_pressed(self):
        page = self.open()
        self.select(page, "left")
        leave = {"a step off the path": lambda: (page.click("#undo"), page.click('#p-journey .ch[data-o="pay-402"]')),
                 "Start over": lambda: page.click("#reset"),
                 "a way in": lambda: (page.click('#tree .n[data-k="pay"]'), page.click('#p-screen [data-entry="resume"]'))}
        for how, go in leave.items():
            with self.subTest(how):
                page.click("#t-journey")
                self.assertTrue(self.try_path(page)["fade"], "the fade is on before the reader leaves the path")
                go()
                self.assertEqual(page.get_attribute('[data-p="0"]', "aria-pressed"), "false")
                now = page.evaluate(FADE)
                self.assertFalse(now["fade"])
                self.assertEqual(set(now["screens"].values()), {"1"})

    def test_a_faded_screen_comes_to_full_when_the_reader_points_at_it_or_it_has_the_focus(self):
        page = self.open()
        self.select(page, "left")
        self.try_path(page)
        page.hover('#tree .n[data-k="auth"] .ring')
        now = page.evaluate(FADE)
        self.assertEqual((now["screens"]["auth"], now["screens"]["bank"]), ("1", "0.65"))
        page.focus('#tree .n[data-k="bank"]')
        self.assertEqual(page.evaluate(FADE)["screens"]["bank"], "1")

    def test_a_path_from_a_way_in_fades_too(self):
        now = self.try_path(self.open(), 4)  # Resume: from the way in "resume" to pay, then conf
        self.assert_faded(now, {"pdp", "cart", "auth", "ship", "bank"})

    def test_a_path_walked_step_by_step_has_no_fade(self):
        page = self.open()
        self.select(page, "left")
        page.click('#p-journey .ch[data-o="pay-202"]')  # the next step of the example path of the first view
        self.assertEqual(page.get_attribute('[data-p="1"]', "aria-pressed"), "true")
        self.assertFalse(page.evaluate(FADE)["fade"])

    def test_the_fade_stays_in_a_different_layout(self):
        page = self.open()
        self.try_path(page)
        self.select(page, "top")
        page.mouse.move(2, LAPTOP[1] - 2)  # on the text, not on a screen
        self.assert_faded(page.evaluate(FADE), self.OFF_PATH)

    def test_a_faded_line_shows_its_band_when_its_card_opens(self):
        page = self.open()
        self.assertTrue(self.try_path(page)["fade"])
        page.evaluate("([x, y]) => peekLine('bank|pay', x, y)", page.evaluate(LINE, ["bank|pay", None]))
        self.assertEqual(page.evaluate("[...document.querySelectorAll('#tree .hit.open')].map(h => getComputedStyle(h).strokeOpacity)"), ["0.25", "0.25"])

    def test_a_second_click_on_the_path_button_keeps_the_fade(self):
        page = self.open()
        self.try_path(page)
        self.assert_faded(self.try_path(page), self.OFF_PATH)

    def test_a_faded_screen_with_an_open_card_is_at_full(self):
        page = self.open()
        self.try_path(page)
        self.click(page, "auth")
        page.mouse.move(LAPTOP[0] - 4, 4)
        now = page.evaluate(FADE)
        self.assertEqual((now["screens"]["auth"], now["screens"]["bank"]), ("1", "0.65"))

    def test_a_faded_screen_with_its_card_in_the_text_part_is_at_full(self):
        page = self.open()
        self.select(page, "left")
        self.try_path(page)
        page.click('#tree .n[data-k="auth"] .ring')
        page.mouse.move(LAPTOP[0] - 4, LAPTOP[1] - 4)  # away from the screen: the focus is on the title of the card
        now = page.evaluate(FADE)
        self.assertEqual((now["screens"]["auth"], now["screens"]["bank"]), ("1", "0.65"))


# The header line and the panel of the ⓘ button, as the reader sees them. A part that is not shown is null.
HEAD = """() => {
  const el = s => document.querySelector(s), seen = s => !!el(s) && el(s).getClientRects().length > 0;
  const box = s => { if (!seen(s)) return null; const r = el(s).getBoundingClientRect();
    return {left: r.left, top: r.top, right: r.right, bottom: r.bottom, width: r.width, height: r.height, middle: (r.top + r.bottom) / 2}; };
  return {header: box('header'), h1: box('header h1'), status: box('#status'), plat: box('#plat'), about: box('#about'), panel: box('#about-panel'),
    open: !!el('#about-panel') && el('#about-panel').matches(':popover-open'), font: getComputedStyle(el('header h1')).fontSize,
    status_text: seen('#status') ? el('#status').textContent : null, intro: seen('#intro') ? el('#intro').textContent : null,
    ver: seen('#ver') ? el('#ver').textContent : null, whatnew: seen('#whatnew'),
    layouts: [...document.querySelectorAll('#lay button')].filter(b => b.getClientRects().length).length,
    focus: document.activeElement.id, width: innerWidth, height: innerHeight,
    sideways: document.documentElement.scrollWidth - document.documentElement.clientWidth};
}"""
# How many times the page draws the tree in 300 ms, while a click on this element has its effects (or without a click, for null)
DRAWS_DURING_CLICK = """s => new Promise(done => { let n = 0; const o = new MutationObserver(() => n++);
  o.observe(document.querySelector('#tree'), {childList: true, attributes: true});
  if (s) document.querySelector(s).click(); setTimeout(() => { o.disconnect(); done(n); }, 300); })"""
INTRO = "Walk a path to light up each screen and see its API calls, events and writes. Tap a screen for its full spec card."
LONG_TITLE = "Signup, onboarding and first purchase of the web shop for new"


class HeaderTest(PageTest):
    def look(self, page):
        return page.evaluate(HEAD)

    def assert_inside(self, box, now, edge=12):
        """The box is at least edge px inside each side of the window."""
        self.assertGreaterEqual(min(box["left"], box["top"], now["width"] - box["right"], now["height"] - box["bottom"]), edge - 0.5, box)

    def test_the_header_is_one_line(self):
        for size in (LAPTOP, SCREEN, PANE):
            page = self.open(size)
            heights = set()
            for layout in ALL:
                with self.subTest(layout, width=size[0]):
                    self.select(page, layout)
                    now = self.look(page)
                    self.assertLessEqual(now["header"]["height"], 64)
                    middles = [now[part]["middle"] for part in ("h1", "status", "plat", "about")]
                    self.assertLessEqual(max(middles) - min(middles), 4, "the parts are in one row")
                    self.assertEqual(now["font"], "24px")
                    heights.add(round(now["header"]["height"], 1))
            self.assertEqual(len(heights), 1, f"the height of the header changes with the layout at {size[0]} px")

    def test_the_about_button_opens_the_panel(self):
        page = self.open()
        page.click("#about")
        now = self.look(page)
        self.assertTrue(now["open"])
        self.assertEqual(now["intro"], INTRO)
        self.assertIn("Version 1.2", now["ver"])
        self.assertTrue(now["whatnew"])
        self.assertEqual(now["layouts"], 6)
        self.assertAlmostEqual(now["panel"]["right"], now["about"]["right"], delta=1)
        self.assertAlmostEqual(now["panel"]["top"], now["about"]["bottom"] + 8, delta=1)
        self.assertLessEqual(now["panel"]["width"], 380)

    def test_escape_a_click_outside_and_the_button_close_the_panel(self):
        page = self.open()
        page.click("#about")
        page.keyboard.press("Tab")
        self.assertTrue(page.evaluate("document.querySelector('#about-panel').contains(document.activeElement)"), "Tab goes into the panel")
        page.keyboard.press("Escape")
        now = self.look(page)
        self.assertEqual((now["open"], now["focus"]), (False, "about"))
        page.click("#about")
        page.mouse.click(10, LAPTOP[1] - 10)
        self.assertFalse(self.look(page)["open"], "a click outside closes it")
        page.click("#about")
        page.click("#about")
        self.assertFalse(self.look(page)["open"], "a second click on the button closes it")

    def test_the_panel_does_not_change_the_tree(self):
        page = self.open()
        for layout in ("tree", "left"):
            with self.subTest(layout):
                before = self.select(page, layout)["tree"]
                # After a layout change, the page can draw the tree one more time. Start when the page is still.
                self.assertTrue(any(page.evaluate(DRAWS_DURING_CLICK, None) == 0 for _ in range(10)), "the page does not become still")
                self.assertEqual(page.evaluate(DRAWS_DURING_CLICK, "#about"), 0, "the tree draws again when the panel opens")
                self.assertTrue(self.look(page)["open"])
                self.assertEqual(page.evaluate(DRAWS_DURING_CLICK, "#about"), 0, "the tree draws again when the panel closes")
                self.assertFalse(self.look(page)["open"])
                self.assertEqual(page.evaluate(LOOK)["tree"], before)

    def test_the_panel_stays_open_after_a_layout_change(self):
        page = self.open()
        page.click("#about")
        for layout in ALL:
            with self.subTest(layout):
                page.click(f'#lay [data-lay="{layout}"]')
                self.assertTrue(self.look(page)["open"])
                self.assertEqual(page.evaluate(LOOK)["pressed"], [layout])

    def test_the_panel_moves_with_the_page(self):
        page = self.open()
        self.select(page, "left")
        page.click("#about")
        page.evaluate("scrollBy(0, 200)")
        self.assertEqual(page.evaluate("scrollY"), 200)
        now = self.look(page)
        self.assertAlmostEqual(now["panel"]["top"], now["about"]["bottom"] + 8, delta=1)

    def test_the_status_tag(self):
        self.assertEqual(self.look(self.open())["status_text"], "Draft")
        self.assertEqual(self.look(self.open(flow={**template(), "status": "Approved"}))["status_text"], "Approved")
        flow = template()
        del flow["status"]
        self.assertIsNone(self.look(self.open(flow=flow))["status"])

    def test_a_phone_has_the_title_and_the_button_in_the_first_row(self):
        page = self.open(PHONE)
        now = self.look(page)
        self.assertLessEqual(now["sideways"], 0)
        self.assertLessEqual(abs(now["h1"]["middle"] - now["about"]["middle"]), 4)
        self.assertGreater(now["plat"]["top"], now["h1"]["bottom"])
        page.click("#about")
        now = self.look(page)
        self.assertTrue(now["open"])
        self.assert_inside(now["panel"], now)
        self.assertEqual(now["layouts"], 0)

    def test_a_card_that_opens_closes_the_panel(self):
        # The panel is above the page. Thus, it would hide a part of a card below it.
        page = self.open()
        page.click("#about")
        page.hover('#tree .n[data-k="pdp"] .ring')
        page.wait_for_timeout(400)
        self.assertTrue(page.evaluate(POPUP)["open"], "the card does not open")
        self.assertFalse(self.look(page)["open"], "the panel stays open above the card")

    def test_a_long_title_on_a_phone_keeps_the_button_in_the_first_row(self):
        page = self.open(PHONE)
        page.evaluate("t => { document.querySelector('header h1').textContent = t; }", "Checkout and payment flow tree")
        now = self.look(page)
        self.assertLessEqual(abs(now["h1"]["middle"] - now["about"]["middle"]), 4)
        self.assertLessEqual(abs(now["status"]["middle"] - now["about"]["middle"]), 4)
        self.assertGreater(now["plat"]["top"], now["h1"]["bottom"])
        self.assertLessEqual(now["sideways"], 0)

    def test_the_panel_closes_when_the_focus_goes_out_of_it(self):
        page = self.open()
        page.focus("#about")
        page.keyboard.press("Enter")
        self.assertTrue(self.look(page)["open"])
        inside = "document.querySelector('#about-panel').contains(document.activeElement)"
        page.keyboard.press("Tab")
        self.assertTrue(page.evaluate(inside), "Tab goes into the panel")
        for _ in range(10):
            page.keyboard.press("Tab")
            if not page.evaluate(inside):
                break
        now = self.look(page)
        self.assertFalse(now["open"], "the panel stays open after the focus goes out of it")
        self.assertTrue(page.evaluate("(a => a !== document.body && a.id !== 'about')(document.activeElement)"),
                        "the focus goes to the next control, not back to the button")

    def test_a_click_on_the_text_of_the_panel_keeps_it_open(self):
        # Such a click moves the focus out of a button of the panel to nothing. The panel must not close then.
        page = self.open()
        page.click("#about")
        page.click('#lay [data-lay="left"]')
        page.click("#intro")
        self.assertTrue(self.look(page)["open"])

    # The points for the review of the plan

    def test_a_long_title_wraps_and_keeps_the_about_button(self):
        page = self.open(PANE)
        page.evaluate("t => { document.querySelector('header h1').textContent = t; }", LONG_TITLE)
        now = self.look(page)
        self.assertLessEqual(now["sideways"], 0)
        self.assertLessEqual(now["about"]["right"], PANE[0] - 12)

    def test_the_line_with_one_platform_and_with_none(self):
        for platforms in (["web"], []):
            with self.subTest(platforms=platforms):
                now = self.look(self.open(flow={**template(), "platforms": platforms}))
                self.assertLessEqual(abs(now["h1"]["middle"] - now["about"]["middle"]), 4)
                self.assertLessEqual(now["header"]["height"], 64)

    def test_a_flow_without_a_version(self):
        flow = template()
        for key in ("version", "status", "updated", "changes"):
            flow.pop(key, None)
        page = self.open(flow=flow)
        self.assertIsNone(self.look(page)["status"])
        page.click("#about")
        now = self.look(page)
        self.assertTrue(now["open"])
        self.assertIsNone(now["ver"])
        self.assertEqual(now["intro"], INTRO)
        self.assertEqual(now["layouts"], 6)

    def test_the_open_panel_stays_in_a_smaller_window(self):
        page = self.open()
        page.click("#about")
        for size in (PANE, PHONE):
            with self.subTest(width=size[0]):
                page.set_viewport_size({"width": size[0], "height": size[1]})
                page.wait_for_timeout(200)
                now = self.look(page)
                self.assertTrue(now["open"])
                self.assert_inside(now["panel"], now)

    def test_a_click_on_a_screen_closes_the_panel_and_opens_the_card(self):
        page = self.open()
        page.click("#about")
        page.click('#tree .n[data-k="cart"] .ring')
        page.wait_for_timeout(300)
        self.assertFalse(self.look(page)["open"])
        now = page.evaluate(POPUP)
        self.assertTrue(now["open"])
        self.assertTrue(now["title"].startswith(template()["screens"]["cart"]["id"]), now["title"])


# Scrollbars of 15 px that take space in the page, as on Windows and Linux. Playwright hides the scrollbars, thus these tests show them.
SCROLLBARS = "document.addEventListener('DOMContentLoaded', () => document.head.insertAdjacentHTML('beforeend', '<style>::-webkit-scrollbar{width:15px;height:15px}</style>'))"


class ScrollbarTest(PageTest):
    LAUNCH = {"ignore_default_args": ["--hide-scrollbars"]}

    def look(self, page):
        return {**page.evaluate(HEAD), "room": page.evaluate("document.documentElement.clientWidth")}

    def test_the_panel_stays_below_its_button_when_a_scrollbar_comes(self):
        page = self.open(before=SCROLLBARS)
        page.click("#about")
        page.click('#lay [data-lay="text"]')  # the text is long: the page gets a scrollbar
        # The page moves the panel in a ResizeObserver, which runs before the browser draws the next frame. Before that frame, the
        # panel is still where it was without the scrollbar. Thus read the page after two frames, as the reader sees it.
        page.evaluate("new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
        now = self.look(page)
        self.assertLess(now["room"], now["width"], "the page has a scrollbar")
        self.assertAlmostEqual(now["panel"]["right"], now["about"]["right"], delta=1)
        self.assertAlmostEqual(now["panel"]["top"], now["about"]["bottom"] + 8, delta=1)

    def test_the_panel_stays_inside_the_window_beside_a_scrollbar(self):
        page = self.open(PHONE, before=SCROLLBARS)
        page.click("#about")
        now = self.look(page)
        self.assertLess(now["room"], now["width"], "the page has a scrollbar")
        self.assertLessEqual(now["panel"]["right"], now["room"] - 12 + 0.5)
        self.assertLessEqual(now["sideways"], 0)


# The row below the tree: the numbers, the legend and the note about the source, each as [left, top, right, bottom]. With a text,
# the script first makes that text the note.
ROW = """note => { if (note) document.querySelector('.sample').textContent = note;
  const box = s => { const r = document.querySelector(s).getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; };
  const root = document.documentElement;
  return {numbers: box('.stats'), legend: box('.key'), note: box('.sample'), tree: box('.treebox'), sideways: root.scrollWidth - root.clientWidth}; }"""
WIDE = ((1100, 860), LAPTOP, SCREEN)  # from a width of 1100px, Tree only has the note in the row of the numbers and the legend
LONG_NOTE = ("Spec agreed at the checkout review on 2 Dec 2026 and changed at the review on 9 Dec 2026. " * 5)[:400]


def height(box):
    return box[3] - box[1]


def middle(box):
    return (box[1] + box[3]) / 2


class NoteTest(PageTest):
    """The note about the source in Tree only, on a wide window."""

    def test_a_short_note_is_in_one_row_with_the_numbers_and_the_legend(self):
        for size in WIDE:
            with self.subTest(width=size[0]):
                row = self.open(size).evaluate(ROW, None)
                numbers, legend, note = row["numbers"], row["legend"], row["note"]
                self.assertLess(height(numbers), 40, "the numbers are on two lines")
                self.assertLess(height(legend), 30, "the legend is on two lines")
                self.assertLess(height(note), 30, "the note is on two lines")
                self.assertLessEqual(numbers[2], legend[0], "the numbers and the legend")
                self.assertLessEqual(legend[2], note[0], "the legend and the note")
                self.assertLess(abs(middle(numbers) - middle(legend)), 10, "the numbers are not in the row of the legend")
                self.assertLess(abs(middle(note) - middle(legend)), 10, "the note is not in the row of the legend")

    def test_a_long_note_leaves_the_legend_on_one_line(self):
        # A long note took all the width of the row. Then the legend had no width: each of its words was on a new line,
        # and the tree lost that height.
        for size in WIDE:
            with self.subTest(width=size[0]):
                page = self.open(size)
                before = page.evaluate(ROW, None)
                row = page.evaluate(ROW, LONG_NOTE)
                self.assertEqual(height(row["legend"]), height(before["legend"]), "the height of the legend changes")
                self.assertFalse(overlap(row["note"], row["legend"]), "the note is on the legend")
                self.assertFalse(overlap(row["note"], row["numbers"]), "the note is on the numbers")
                self.assertLessEqual(row["note"][2], row["tree"][2], "the note goes out of the box of the tree")
                self.assertLessEqual(row["sideways"], 0, "the page moves to the side")


if __name__ == "__main__":
    unittest.main()
