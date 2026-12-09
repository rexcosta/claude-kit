#!/usr/bin/env python3
"""Build a flow-tree page from a flow JSON file, or pull the JSON out of a page.

Build a new page from the template:
    python3 build_page.py flow.json out.html --title "Signup Flow Tree" \
        --heading "Signup flow tree" --intro "One line on what to do here." \
        --note "Draft spec from the onboarding kickoff"

Update an existing page (keeps its look and texts, swaps only the data):
    python3 build_page.py flow.json out.html --base current.html

Same, but also move the page to the current engine (new features, fixes). Keeps
the page's title, heading, intro, source note and colours; other hand edits to
the old page's HTML are replaced by the template's:
    python3 build_page.py flow.json out.html --base current.html --upgrade

Pull the data out of a page so it can be edited:
    python3 build_page.py --extract page.html > flow.json

--note "" removes the small source line under the tree.

Screen images with relative paths (screens/cart.webp) are looked up next to the
output page. By default they stay separate files: the script lists them, and
they must be published with the page under the same paths. --embed inlines them
as data: URIs instead, for a single self-contained file. Standard library only.
"""
import argparse
import base64
import html
import json
import os
import re
import sys

MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
        ".webp": "image/webp", ".svg": "image/svg+xml"}


def local_images(flow):
    """Yield every image entry whose src is a relative file path."""
    for s in (flow.get("screens") or {}).values():
        for im in s.get("images") or []:
            src = im.get("src", "")
            if src and not re.match(r"^(data:|[a-z][a-z0-9+.-]*:|//)", src, re.I):
                yield im

BLOCK = re.compile(r'(<script type="application/json" id="flow">)(.*?)(</script>)', re.S)
ENGINE = re.compile(r'<meta name="generator" content="flow-tree (\d+)">')
TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "flow-tree-template.html")
# The intro (group 2): in the panel of the ⓘ button, or, in older pages without that panel, right after the heading
INTRO = (re.compile(r'(<p id="intro">)(.*?)(</p>)', re.S), re.compile(r'(</h1>\s*<p>)(.*?)(</p>)', re.S))


def find_intro(page):
    """The match of the intro of the page, in the first place of INTRO that the page has, or None."""
    return next(filter(None, (p.search(page) for p in INTRO)), None)


def set_intro(page, text):
    """Put this HTML in the intro of the page. A page without an intro stays the same."""
    m = find_intro(page)
    return page[:m.start(2)] + text + page[m.end(2):] if m else page


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("flow", help="flow JSON file (or the page, with --extract)")
    ap.add_argument("out", nargs="?", help="page to write")
    ap.add_argument("--extract", action="store_true", help="print the page's flow JSON and stop")
    ap.add_argument("--base", help="existing page to update instead of the template")
    ap.add_argument("--title", help="browser tab title, two to four words")
    ap.add_argument("--heading", help="h1 on the page")
    ap.add_argument("--intro", help="one line in the ⓘ panel of the page")
    ap.add_argument("--note", help="small source line under the tree; empty string removes it")
    ap.add_argument("--upgrade", action="store_true", help="with --base: use the template's engine, keep the base page's texts and colours")
    ap.add_argument("--embed", action="store_true", help="inline screen images as data: URIs (one self-contained file)")
    a = ap.parse_args()

    if a.extract:
        m = BLOCK.search(open(a.flow, encoding="utf-8").read())
        if not m:
            sys.exit("No flow JSON block in that page.")
        print(json.dumps(json.loads(m.group(2)), indent=2, ensure_ascii=False))
        return
    if not a.out:
        sys.exit("Give an output path.")

    flow = json.load(open(a.flow, encoding="utf-8"))
    here = os.path.dirname(os.path.abspath(a.out))
    files, missing = [], []
    for im in local_images(flow):
        path = os.path.normpath(os.path.join(here, im["src"]))
        if not os.path.isfile(path):
            missing.append(im["src"])
        elif a.embed:
            mime = MIME.get(os.path.splitext(path)[1].lower(), "application/octet-stream")
            im["src"] = f"data:{mime};base64," + base64.b64encode(open(path, "rb").read()).decode()
        elif im["src"] not in files:
            files.append(im["src"])
    if missing and a.embed:
        sys.exit("Can't embed images that aren't next to the page: " + ", ".join(missing))
    if missing:
        print("Not found next to the page (fine only if the published artifact already has them): " + ", ".join(missing))
    template = open(TEMPLATE, encoding="utf-8").read()
    page = open(a.base, encoding="utf-8").read() if a.base else template
    if not BLOCK.search(page):
        sys.exit("The base page has no flow JSON block; build from the template instead.")
    engine = lambda p: int(ENGINE.search(p).group(1)) if ENGINE.search(p) else 0
    if a.upgrade and not a.base:
        sys.exit("--upgrade needs --base, the page to upgrade.")
    if a.base and a.upgrade:
        old = page
        page = template
        keep = [(r"(<title>).*?(</title>)", r"<title>(.*?)</title>"),
                (r'(<header class="top wrap">.*?<h1>).*?(</h1>)', r'<header class="top wrap">.*?<h1>(.*?)</h1>'),
                (r"(:root\{).*?(\})", r":root\{(.*?)\}")]
        for put, get in keep:
            m = re.search(get, old, re.S)
            if m:
                page = re.sub(put, lambda x: x.group(1) + m.group(1) + x.group(2), page, count=1, flags=re.S)
        m = find_intro(old)
        if m:
            page = set_intro(page, m.group(2))
        m = re.search(r'<p class="sample">(.*?)</p>', old, re.S)
        if m:
            page = re.sub(r'(<p class="sample">).*?(</p>)', lambda x: x.group(1) + m.group(1) + x.group(2), page, count=1, flags=re.S)
        else:
            page = re.sub(r'\n?<!-- EDIT: where the spec comes from.*?-->\n?<p class="sample">.*?</p>', "", page, count=1, flags=re.S)
            page = re.sub(r'\n?<p class="sample">.*?</p>', "", page, count=1, flags=re.S)
        print(f"Upgraded the page engine from {engine(old) or 'an older version'} to {engine(template)}.")
    elif a.base and engine(page) < engine(template):
        print(f"Note: this page uses an older page engine ({engine(page) or 'before version numbers'}; current is {engine(template)}). "
              "Add --upgrade to get the current features.")
    data = json.dumps(flow, indent=2, ensure_ascii=False)
    if "</script" in data.lower():
        sys.exit("A text field contains '</script'; reword it.")
    page = BLOCK.sub(lambda m: m.group(1) + "\n" + data + "\n" + m.group(3), page, count=1)

    esc = lambda s: html.escape(s, quote=False)
    if a.title is not None:
        page = re.sub(r"<title>.*?</title>", lambda m: f"<title>{esc(a.title)}</title>", page, count=1, flags=re.S)
    if a.heading is not None:
        page = re.sub(r'(<header class="top wrap">.*?<h1>).*?(</h1>)', lambda m: m.group(1) + esc(a.heading) + m.group(2), page, count=1, flags=re.S)
    if a.intro is not None:
        page = set_intro(page, esc(a.intro))
    if a.note is not None:
        if a.note:
            page = re.sub(r'(<p class="sample">).*?(</p>)', lambda m: m.group(1) + esc(a.note) + m.group(2), page, count=1, flags=re.S)
        else:
            page = re.sub(r'\n?<!-- EDIT: where the spec comes from.*?-->\n?<p class="sample">.*?</p>', "", page, count=1, flags=re.S)
            page = re.sub(r'\n?<p class="sample">.*?</p>', "", page, count=1, flags=re.S)

    with open(a.out, "w", encoding="utf-8") as f:
        f.write(page)
    print("Wrote", a.out, f"({os.path.getsize(a.out) // 1024} KB)")
    if files:
        print("Publish these image files with the page, under the same paths:")
        for f in files:
            print("  " + f)


if __name__ == "__main__":
    main()
