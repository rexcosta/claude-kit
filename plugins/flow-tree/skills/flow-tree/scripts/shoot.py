#!/usr/bin/env python3
"""Optional render check for a flow-tree page.

Opens the page at phone (390px) and laptop (1280px) width, saves screenshots,
reports script errors and sideways scrolling, plays every example path, opens
every screen card, starts from every way in, switches platforms, opens the HTTP
details, and checks the
All screens tab: the version line and What changed link, the test case export
and the generated tables (also as stacked tables on the phone). Then it selects
each layout at laptop width and in a 720px pane, and in Tree only it points at
every screen and opens its pop-up, and it stops the mouse on every line and
opens the card of the line. Needs
Playwright with Chromium (pip install playwright && python -m playwright install chromium).

Look at phone-tree.png (the tree alone) and phone-1.png, phone-2.png... (the
phone page one screen at a time); phone.png is the whole page in one tall image.
layout-tree.png is the page as it opens on a laptop. layout-popup.png is the
pop-up while the reader points at a screen, and layout-popup-open.png after a
click. layout-line-popup.png is the card of a line in the pop-up. There is one
layout-NAME.png and one pane-NAME.png (720px) for each layout.

Usage: python3 shoot.py page.html out_dir
"""
import argparse
import json
import os
import re
import sys


def open_page(browser, url, name, w, h, problems):
    page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=2)
    page.on("pageerror", lambda e: problems.append(f"{name}: script error: {e}"))
    # The page loads nothing from the network. Block the network so the check works offline.
    page.route("**/*", lambda r: r.abort() if r.request.url.startswith("http") else r.continue_())
    page.goto(url)
    page.wait_for_timeout(500)
    return page


def open_about(page):
    """Open the panel of the ⓘ button, if the page has one and it is closed. Older pages show the layout buttons and the
    version line in the header itself."""
    if page.locator("#about").count() and not page.evaluate("document.querySelector('#about-panel').matches(':popover-open')"):
        page.click("#about")


def close_about(page):
    """Close the panel of the ⓘ button, if it is open. An open panel is above the page and stops the clicks there."""
    page.evaluate("(p => p && p.matches(':popover-open') && p.hidePopover())(document.querySelector('#about-panel'))")


def pick_layout(page, layout):
    """Click a layout button, and close the panel of the ⓘ button again, as the reader does. Then move the pointer off the
    tree: a pointer that stays on a connection opens the pop-up of the connection, and the screenshots show it."""
    open_about(page)
    page.click(f'#lay [data-lay="{layout}"]')
    close_about(page)
    page.mouse.move(2, 2)


def check_version(page, flow, problems):
    """The version line, and the list of changes that What changed opens."""
    if not flow.get("version"):
        return
    open_about(page)
    print("version line:", page.inner_text("#ver") if page.is_visible("#ver") else "(not shown)")
    if not page.is_visible("#ver"):
        problems.append("the flow has a version but the version line is not shown")
    elif page.locator("#whatnew").count():
        page.click("#whatnew")
        page.wait_for_timeout(150)
        if page.get_attribute("#t-rules", "aria-selected") != "true" or page.evaluate("document.activeElement.id") != "changelog":
            problems.append("What changed did not open the changelog")
    close_about(page)


def check_entries(page, flow, problems):
    """Start from each entry point in the Journey tab. The tab must show the screen that the entry point opens."""
    screens = flow.get("screens") or {}
    for e in flow.get("entries") or []:
        if not isinstance(e, dict) or e.get("to") not in screens:
            continue
        page.click("#t-journey")
        page.click("#reset")
        page.wait_for_timeout(100)
        button = page.locator(f'#p-journey [data-entry="{e["id"]}"]')
        if not button.count():
            problems.append(f"way in '{e['id']}' has no button at the start of the journey")
            continue
        button.click()
        page.wait_for_timeout(150)
        head = page.inner_text("#p-journey .now")
        sub = page.locator("#p-journey .sub")  # a goal screen without exits has the title "Path complete": its ID is in the line below
        head += f" ({sub.first.inner_text()})" if sub.count() else ""
        print(f"way in '{e['id']}': opens on", head)
        if screens[e["to"]].get("id", "") not in head:
            problems.append(f"way in '{e['id']}' should open {screens[e['to']].get('id')}, but the journey shows {head}")


def check_popup(page, name, screens, out_dir, problems):
    """Tree only: point at each screen, and its card opens in a pop-up. Then click a screen: the pop-up gets its tabs."""
    pick_layout(page, "tree")
    for k, s in [*screens.items(), next(iter(screens.items()))]:  # the first screen again, for the screenshots
        page.mouse.move(2, 2)
        page.keyboard.press("Escape")
        page.hover(f'#tree .n[data-k="{k}"] .ring')
        page.wait_for_timeout(350)
        if not page.is_visible("#panel") or not page.inner_text("#p-screen h2").startswith(s.get("id", "")):
            problems.append(f"{name}: the card of '{k}' does not open when the mouse is on the screen")
            continue
        box, window = page.locator("#panel").bounding_box(), page.viewport_size
        if min(box["x"], box["y"]) < 0 or box["x"] + box["width"] > window["width"] or box["y"] + box["height"] > window["height"]:
            problems.append(f"{name}: the pop-up of '{k}' goes past the edge of the window")
    page.screenshot(path=os.path.join(out_dir, f"{name}-popup.png"))
    page.click(f'#tree .n[data-k="{k}"] .ring')
    page.wait_for_timeout(350)
    page.screenshot(path=os.path.join(out_dir, f"{name}-popup-open.png"))
    if not page.is_visible("#panel") or not page.is_visible("#t-rules"):
        problems.append(f"{name}: a click on '{k}' does not keep the pop-up open with its tabs")
    page.keyboard.press("Escape")


# A point of the line with this key, [x, y] in the window, where the hover area of the line is the top element: the middle first,
# then points nearer to the ends. null if screens or labels cover all the points.
LINE_POINT = """key => { const parts = [...document.querySelectorAll(`#tree .hit[data-line="${key}"]`)];
  if (parts.length) parts[0].scrollIntoView({block: 'nearest', inline: 'center'});
  for (const t of [.5, .4, .6, .3, .7, .2, .8, .1, .9]) for (const p of parts) {
    const q = p.getPointAtLength(p.getTotalLength() * t).matrixTransform(p.getScreenCTM()), hit = document.elementFromPoint(q.x, q.y)?.closest('#tree .hit');
    if (hit && hit.dataset.line === key) return [q.x, q.y];
  }
  return null; }"""


def check_line_popup(page, name, out_dir, problems):
    """Tree only: stop the mouse on each line, and the card of the line opens in the pop-up."""
    pick_layout(page, "tree")
    keys = page.evaluate("[...new Set([...document.querySelectorAll('#tree .hit')].map(h => h.dataset.line))]")
    for key in [*keys, *keys[:1]]:  # the first line again, for the screenshot
        page.mouse.move(2, 2)
        page.keyboard.press("Escape")
        at = page.evaluate(LINE_POINT, key)
        if not at:
            problems.append(f"{name}: screens or labels cover all the line '{key}'")
            continue
        page.mouse.move(*at, steps=4)
        page.wait_for_timeout(400)
        if not page.is_visible("#p-line") or page.get_attribute("#p-line", "data-line") != key:
            problems.append(f"{name}: the card of the line '{key}' does not open when the mouse stops on it")
            continue
        box, window = page.locator("#panel").bounding_box(), page.viewport_size
        if min(box["x"], box["y"]) < 0 or box["x"] + box["width"] > window["width"] or box["y"] + box["height"] > window["height"]:
            problems.append(f"{name}: the pop-up of the line '{key}' goes past the edge of the window")
    if keys:
        page.screenshot(path=os.path.join(out_dir, f"{name}-line-popup.png"))
    page.keyboard.press("Escape")


def check_layouts(browser, url, out_dir, problems, screens):
    """Select each layout in the header, and save a screenshot of it."""
    for name, w in (("layout", 1280), ("pane", 720)):
        page = open_page(browser, url, name, w, 860, problems)
        layouts = page.evaluate("[...document.querySelectorAll('#lay button')].map(b => b.dataset.lay)")
        for layout in layouts:
            pick_layout(page, layout)
            page.wait_for_timeout(200)
            page.screenshot(path=os.path.join(out_dir, f"{name}-{layout}.png"))
            over = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
            if over > 0:
                problems.append(f"{name} at {w}px, layout '{layout}': page scrolls sideways by {over}px")
        if page.locator("#shut").count():
            check_popup(page, name, screens, out_dir, problems)
        if page.locator("#p-line").count():  # older pages have no card for the lines
            check_line_popup(page, name, out_dir, problems)
        page.close()
    print("layouts:", ", ".join(layouts) or "none (older page code; build_page.py --upgrade adds them)")


def main(page_path, out_dir):
    from playwright.sync_api import sync_playwright  # here, so that --help works without Playwright

    os.makedirs(out_dir, exist_ok=True)
    html = open(page_path, encoding="utf-8").read()
    flow = json.loads(re.search(r'<script type="application/json" id="flow">(.*?)</script>', html, re.S).group(1))
    url = "file://" + os.path.abspath(page_path)
    problems = []
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Exception:
            browser = p.chromium.launch(executable_path="/usr/bin/google-chrome")
        for name, w, h, full in (("phone", 390, 844, True), ("laptop", 1280, 860, False)):
            page = open_page(browser, url, name, w, h, problems)
            page.screenshot(path=os.path.join(out_dir, f"{name}.png"), full_page=full)
            over = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
            if over > 0:
                problems.append(f"{name}: page scrolls sideways by {over}px")
            if name == "phone":
                # The full page is too tall to inspect as one image: save the tree on its own,
                # plus the page cut into slices one screen high (phone-1.png, phone-2.png, ...).
                page.locator(".treebox").screenshot(path=os.path.join(out_dir, "phone-tree.png"))
                total = page.evaluate("document.documentElement.scrollHeight")
                for i in range(min(12, -(-total // h))):
                    page.screenshot(path=os.path.join(out_dir, f"phone-{i + 1}.png"), full_page=True,
                                    clip={"x": 0, "y": i * h, "width": w, "height": min(h, total - i * h)})
                # The All screens tab with its generated tables open (they stack into cards on a phone)
                page.click("#t-rules")
                page.wait_for_timeout(150)
                page.evaluate("document.querySelectorAll('#p-rules details.exp').forEach(d => { if (!d.querySelector('pre')) d.open = true; })")
                page.wait_for_timeout(150)
                page.locator("#p-rules").screenshot(path=os.path.join(out_dir, "phone-all-screens.png"))
                over = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
                if over > 0:
                    problems.append(f"phone: the All screens tab scrolls sideways by {over}px with its tables open")
                page.click("#t-journey")
            if name == "laptop":
                if page.locator('#lay [data-lay="left"]').count():  # the checks below read the text beside the tree
                    pick_layout(page, "left")
                for i, preset in enumerate(flow.get("presets") or []):
                    page.click(f'[data-p="{i}"]')
                    page.wait_for_timeout(len(preset["steps"]) * 450 + 600)
                    sub = page.locator("#p-journey .sub")
                    detail = f" ({sub.first.inner_text()})" if sub.count() else ""
                    print(f"path '{preset['label']}': ends on", page.inner_text("#p-journey .now") + detail)
                check_entries(page, flow, problems)
                page.screenshot(path=os.path.join(out_dir, "laptop-after-paths.png"))
                broken, shown = [], 0
                for k, s in flow["screens"].items():
                    page.click(f'#tree .n[data-k="{k}"]')
                    page.wait_for_timeout(250 if s.get("images") else 80)
                    imgs = page.evaluate("[...document.querySelectorAll('#p-screen img')].map(i => [i.getAttribute('src').slice(0, 60), i.complete, i.naturalWidth])")
                    shown += len(imgs)
                    broken += [f"{k}: {src}" for src, done, w in imgs if done and w == 0]
                print("opened", len(flow["screens"]), "screen cards,", shown, "images")
                if broken:
                    problems.append("broken images: " + "; ".join(broken))
                first = next((k for k, s in flow["screens"].items() if s.get("images")), None)
                if first:
                    page.click(f'#tree .n[data-k="{first}"]')
                    page.wait_for_timeout(200)
                    page.click("#p-screen .zoom")
                    page.wait_for_timeout(300)
                    page.screenshot(path=os.path.join(out_dir, "laptop-image-viewer.png"))
                    if page.is_hidden("#lb"):
                        problems.append("tapping an image did not open the viewer")
                    page.keyboard.press("Escape")
                    page.wait_for_timeout(100)
                    if not page.is_hidden("#lb"):
                        problems.append("Escape did not close the image viewer")
                plats = flow.get("platforms") or []
                if len(plats) > 1:
                    for p in plats:
                        page.click(f'[data-pl="{p}"]')
                        page.wait_for_timeout(100)
                        page.click(f'#tree .n[data-k="{flow["start"]}"]')
                        page.wait_for_timeout(100)
                    print("switched platforms:", ", ".join(plats))
                def has_http(s):
                    en = s.get("enter") or {}
                    return "req" in en or "res" in en or any("req" in x or any("res" in o for o in x.get("out") or []) for x in s.get("exits") or [])
                with_http = next((k for k, s in flow["screens"].items() if has_http(s)), None)
                if with_http:
                    page.click(f'#tree .n[data-k="{with_http}"]')
                    page.wait_for_timeout(150)
                if with_http and page.locator("#p-screen [data-http]").count():
                    page.click("#p-screen [data-http]")
                    page.wait_for_timeout(200)
                    opened = page.evaluate("document.querySelectorAll('#p-screen details.http[open]').length")
                    page.screenshot(path=os.path.join(out_dir, "laptop-http.png"), full_page=True)
                    print("HTTP details open after the toggle:", opened)
                    if not opened:
                        problems.append("the HTTP details toggle did not open anything")
                check_version(page, flow, problems)
                page.click("#t-rules")
                page.wait_for_timeout(150)
                cover = page.locator("#p-rules h3:text-is('Test cases') + p")
                if cover.count():
                    print("test cases:", cover.inner_text())
                    text = page.evaluate("exportText('tests')")
                    n = text.count("\n  Scenario:")
                    expect = page.evaluate("allTests().n")
                    print(f"exported {n} scenarios, {len(text.splitlines())} lines")
                    if n != expect or "undefined" in text or "null" in text:
                        problems.append(f"the test export looks wrong ({n} scenarios, expected {expect}, or it contains undefined/null)")
                    open(os.path.join(out_dir, "all-tests.feature"), "w", encoding="utf-8").write(text + "\n")
                for kind in ("ids", "events", "endpoints"):
                    if page.locator(f'[data-copy="{kind}"]').count():
                        csv = page.evaluate(f"exportText('{kind}')")
                        rows = len(csv.splitlines()) - 1
                        print(f"{kind} table: {rows} rows")
                        if rows < 1 or "undefined" in csv:
                            problems.append(f"the {kind} table export looks empty or broken")
                        open(os.path.join(out_dir, f"{kind}.csv"), "w", encoding="utf-8").write(csv + "\n")
                page.evaluate("document.querySelectorAll('#p-rules details.exp').forEach(d => d.open = true)")
                page.wait_for_timeout(150)
                page.screenshot(path=os.path.join(out_dir, "laptop-all-screens.png"), full_page=True)
            page.close()
        check_layouts(browser, url, out_dir, problems, flow.get("screens") or {})
        browser.close()
    print("\n".join(problems) or "No script errors or sideways scrolling.")
    print("Screenshots in", out_dir, "(start with phone-tree.png and phone-1.png). The test export and tables are saved there too.")
    return 1 if problems else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("page", help="the flow-tree page (.html)")
    ap.add_argument("out_dir", help="the folder for the screenshots, the test cases and the tables")
    a = ap.parse_args()
    sys.exit(main(a.page, a.out_dir))
