#!/usr/bin/env python3
"""Optional render check for a flow-tree page.

Opens the page at phone (390px) and laptop (1280px) width, saves screenshots,
reports script errors and sideways scrolling, plays every example path, opens
every screen card, starts from every way in, switches platforms, opens the HTTP
details, and checks the
All screens tab: the version line and What changed link, the test case export
and the generated tables (also as stacked tables on the phone). Then it selects
each layout at laptop width and in a 720px pane. Needs
Playwright with Chromium (pip install playwright && python -m playwright install chromium).

Look at phone-tree.png (the tree alone) and phone-1.png, phone-2.png... (the
phone page one screen at a time); phone.png is the whole page in one tall image.
layout-top.png and pane-top.png show the horizontal tree; there is one
layout-NAME.png and one pane-NAME.png for each layout.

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


def check_layouts(browser, url, out_dir, problems):
    """Select each layout of the title band, and save a screenshot of it."""
    for name, w in (("layout", 1280), ("pane", 720)):
        page = open_page(browser, url, name, w, 860, problems)
        layouts = page.evaluate("[...document.querySelectorAll('#lay button')].map(b => b.dataset.lay)")
        for layout in layouts:
            page.click(f'#lay [data-lay="{layout}"]')
            page.wait_for_timeout(200)
            page.screenshot(path=os.path.join(out_dir, f"{name}-{layout}.png"))
            over = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
            if over > 0:
                problems.append(f"{name} at {w}px, layout '{layout}': page scrolls sideways by {over}px")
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
                for i, preset in enumerate(flow.get("presets") or []):
                    page.click(f'[data-p="{i}"]')
                    page.wait_for_timeout(len(preset["steps"]) * 450 + 600)
                    sub = page.locator("#p-journey .sub")
                    detail = f" ({sub.first.inner_text()})" if sub.count() else ""
                    print(f"path '{preset['label']}': ends on", page.inner_text("#p-journey .now") + detail)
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
                    print(f"way in '{e['id']}': opens on", head)
                    if screens[e["to"]].get("id", "") not in head:
                        problems.append(f"way in '{e['id']}' should open {screens[e['to']].get('id')}, but the journey shows {head}")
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
                if flow.get("version"):
                    print("version line:", page.inner_text("#ver") if page.is_visible("#ver") else "(not shown)")
                    if not page.is_visible("#ver"):
                        problems.append("the flow has a version but the version line is not shown")
                    elif page.locator("#whatnew").count():
                        page.click("#whatnew")
                        page.wait_for_timeout(150)
                        if page.get_attribute("#t-rules", "aria-selected") != "true" or page.evaluate("document.activeElement.id") != "changelog":
                            problems.append("What changed did not open the changelog")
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
        check_layouts(browser, url, out_dir, problems)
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
