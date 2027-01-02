"""Tests of the walkthrough page: the template, the page in a browser, and check_page.py.

The tests in a browser use Playwright with Chromium. If the computer does not have them, Python skips these tests.
The classes at the end of this file run the same tests in WebKit, the engine of Safari. Python skips them when WebKit
is not installed (python3 -m playwright install webkit).

Run them from the repository folder:
    python3 -m unittest discover -s plugins/walkthrough/skills/walkthrough/scripts
"""
import copy
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

import check_page
import fixture
import make_prism
import review_answers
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
# The counter of the changes, then aria-disabled of the up arrow and of the down arrow
ARROWS = """() => [document.getElementById('code-count').textContent,
                   ...['code-prev', 'code-next'].map(id => document.getElementById(id).getAttribute('aria-disabled'))]"""
SCROLL_TOP = "document.getElementById('code-lines').scrollTop"
# The switch of the removed lines at the top of the code panel, and the rows of the removed lines
SWITCH = "#code-removed"
REMOVED = "#code-lines .removed"
OPACITY = "selector => getComputedStyle(document.querySelector(selector)).opacity"
# The path at the top of the code panel, and the notes after it
HEAD_PATH = "#code-file .path"
HEAD_NOTES = "#code-file .code-note"
# The rows of the list of a commit item: the class and the text of each text of the row. The path and the old path of
# a file are in one cell.
LIST_ROWS = ("rows => rows.map(row => [...row.querySelectorAll('span')].filter(cell => !cell.children.length)"
             ".map(cell => [cell.className, cell.textContent]))")
# For each row of a list, the box of each text of the row, in the sequence of LIST_ROWS: left, top, right, and bottom
# in pixels
LIST_BOXES = """rows => rows.map(row => [...row.querySelectorAll('span')].filter(cell => !cell.children.length)
    .map(cell => { const box = cell.getBoundingClientRect();
                   return [box.left, box.top, box.right, box.bottom].map(Math.round); }))"""
ITEM = 'article[data-id="%s"]'
APPROVE = ITEM + " button.approve"
DISAPPROVE = ITEM + " button.disapprove"
SUBMIT = ITEM + " button.submit"
FINISH = ITEM + " button.finish"
# The row of the two submit buttons of an item: whether it shows, then Submit (null when the item has no Submit, else
# whether it is enabled), and "Submit and end walkthrough" (whether it is enabled). "Shows" is the `display` of the
# style, not the `hidden` property: a rule of the page for `display` can make an element with `hidden` show.
SUBMITS = """id => { const row = document.querySelector(`article[data-id="${id}"] > .submits`);
  const submit = row.querySelector('.submit'), finish = row.querySelector('.finish');
  const shows = element => getComputedStyle(element).display !== 'none';
  return {row: shows(row), submit: shows(submit) ? !submit.disabled : null, finish: !finish.disabled}; }"""
# The text of the message of a commit item
MESSAGE = ITEM + " > .message > pre"
# The font of a message: its family, its size in px, and the number of lines that the element shows
FONT = """pre => { const style = getComputedStyle(pre);
  return {family: style.fontFamily, size: parseFloat(style.fontSize),
          lines: Math.round(pre.getBoundingClientRect().height / parseFloat(style.lineHeight))}; }"""
OPTION = ITEM + ' .option[data-n="%d"]'
OSTEP = OPTION + ' .ostep[data-k="%d"]'
PICK = OPTION + " button.pick"
# The mark of an item as the page shows it: data-mark, the two buttons, and the text of the note (null when it is hidden)
MARK = """id => { const item = document.querySelector(`article[data-id="${id}"]`), note = item.querySelector(':scope > .note');
  return {mark: item.dataset.mark || null, approve: item.querySelector('.approve').getAttribute('aria-pressed'),
          disapprove: item.querySelector('.disapprove').getAttribute('aria-pressed'), note: note.hidden ? null : note.value}; }"""
# The ID of the item whose note has the focus
NOTE_FOCUS = "() => document.activeElement.matches('article.item > textarea.note') ? document.activeElement.parentElement.dataset.id : null"
# Whether all the text of the answers is selected, with the focus in it
ALL_SELECTED = """() => { const a = document.getElementById('answers');
  return document.activeElement === a && a.selectionStart === 0 && a.selectionEnd === a.value.length; }"""
# The texts of the Send dialog. In a new session, the user types the command of the skill before the answers.
NEW_SESSION = " In a new session, type /walkthrough:walkthrough before the text."
COPIED = "Copied. Paste it into Claude Code." + NEW_SESSION
NOT_COPIED = "Copy this text and paste it into Claude Code." + NEW_SESSION
# A browser that does not let the page use localStorage
NO_STORAGE = "Object.defineProperty(window, 'localStorage', {get() { throw new DOMException('denied', 'SecurityError'); }});"
# A browser that reads localStorage, but cannot write to it
FULL_STORAGE = "Storage.prototype.setItem = () => { throw new DOMException('full', 'QuotaExceededError'); };"
# navigator.clipboard.writeText fails, and `copies` records the attempts of the page to copy
NO_WRITE_TEXT = """window.copies = [];
navigator.clipboard.writeText = () => { copies.push('writeText'); return Promise.reject(new DOMException('denied', 'NotAllowedError')); };"""
# The copy command fails too
NO_COPY = NO_WRITE_TEXT + "\ndocument.execCommand = command => { copies.push(command); return false; };"
# A clipboard in the page, for the tests in WebKit. Chromium without a window has its own clipboard, but WebKit writes
# to the clipboard of the computer: a test would replace the text that the person copied. This script runs before the
# scripts of the page. It replaces the functions of the browser in the prototypes: writeText, readText, and the copy
# command use a value of the page, and write and read refuse.
PAGE_CLIPBOARD = """(() => {
  let text = '';
  const refuse = () => Promise.reject(new DOMException('not in a test', 'NotAllowedError'));
  Clipboard.prototype.writeText = value => { text = String(value); return Promise.resolve(); };
  Clipboard.prototype.readText = () => Promise.resolve(text);
  Clipboard.prototype.write = refuse;
  Clipboard.prototype.read = refuse;
  const command = Document.prototype.execCommand;
  Document.prototype.execCommand = function (name, ...rest) {
    if (name !== 'copy' && name !== 'cut') return command.call(this, name, ...rest);
    const field = document.activeElement;
    text = field && typeof field.value === 'string' ? field.value.slice(field.selectionStart, field.selectionEnd) : String(getSelection());
    return true;
  };
})();"""
# True when the page does not have the copy functions of the browser: PAGE_CLIPBOARD replaced them in the prototypes.
# PageTest.open stops a test in WebKit if this is not true, before the test can write to the clipboard of the computer.
# A different function of navigator.clipboard or of document is not sufficient: a test can call
# Clipboard.prototype.writeText, as test_send_when_the_page_cannot_copy does.
PAGE_CLIPBOARD_ON = """() => [Clipboard.prototype.writeText, Clipboard.prototype.readText, Clipboard.prototype.write, Clipboard.prototype.read,
  Document.prototype.execCommand].every(copy => typeof copy === 'function' && !Function.prototype.toString.call(copy).includes('[native code]'))"""
# The colored pieces of row n (from 1) of the code panel: the class names and the text of each span in it
PIECES = """n => [...document.querySelectorAll('#code-lines .ln')[n - 1].querySelectorAll('.src span')]
  .map(s => [s.className, s.textContent])"""
# The colored pieces of the removed lines that the panel shows, and of its highlighted lines
REMOVED_PIECES = "() => [...document.querySelectorAll('#code-lines .removed .src span')].map(s => [s.className, s.textContent])"
HL_PIECES = "() => [...document.querySelectorAll('#code-lines .ln.hl .src span')].map(s => [s.className, s.textContent])"
# The color of the first element of a selector
COLOR = "selector => getComputedStyle(document.querySelector(selector)).color"
SPANS = "#code-lines .src span"
# A browser that keeps each animation frame until RUN_FRAMES: the page shows the lines of a large file, and the work
# for its colors waits. RUN_FRAMES gives the frames to the page, and then the browser has its frames again.
HOLD_FRAMES = """window.held = []; window.realFrame = window.requestAnimationFrame;
window.requestAnimationFrame = f => { held.push(f); return 0; };"""
RUN_FRAMES = "() => { window.requestAnimationFrame = window.realFrame; for (const f of held.splice(0)) f(performance.now()); }"
# Whether each row of the code panel has a colored piece
ALL_COLORED = "() => [...document.querySelectorAll('#code-lines .ln .src')].every(s => s.querySelector('span'))"
# A hook after the hooks of Prism: the first piece (at each level) whose text is only the character `sign` becomes a
# "plain-text" piece
PLAIN_TEXT_HOOK = """sign => Prism.hooks.add('after-tokenize', env => {
  const put = pieces => pieces.some((piece, i) => typeof piece !== 'string' && (piece.content === sign
    ? pieces.splice(i, 1, new Prism.Token('plain-text', sign)) : Array.isArray(piece.content) && put(piece.content)));
  put(env.tokens);
})"""
# A hook after the hooks of Prism: the tag pieces at the top level with the numbers `numbers` (from 1) become text
# with no piece
TAGS_TO_TEXT_HOOK = """numbers => Prism.hooks.add('after-tokenize', env => {
  const text = piece => (typeof piece === 'string' ? piece : [].concat(piece.content).map(text).join(''));
  const tags = env.tokens.map((piece, i) => (piece.type === 'tag' ? i : -1)).filter(i => i >= 0);
  for (const number of numbers) if (tags[number - 1] !== undefined) env.tokens[tags[number - 1]] = text(env.tokens[tags[number - 1]]);
})"""
# Count the calls of Prism.tokenize in `tokenized`
COUNT_TOKENIZE = """() => { window.tokenized = 0; const real = Prism.tokenize;
  Prism.tokenize = (...args) => { tokenized += 1; return real.apply(Prism, args); }; }"""
# A file with more characters has no colors (LATER_LIMIT in the template)
LATER_LIMIT = 200000
# The milliseconds of a wait for the work on a large file: the page needs much less, but a computer with much other
# work can make this work slow
SLOW = 30000
# The tables of the languages in the template: file extension, file name, and #! program → Prism name
LANGUAGES = {"rb": "ruby", "rake": "ruby", "gemspec": "ruby", "ru": "ruby", "swift": "swift", "kt": "kotlin",
             "kts": "kotlin", "php": "php", "phtml": "php", "java": "java", "cs": "csharp", "csx": "csharp", "cpp": "cpp",
             "cc": "cpp", "cxx": "cpp", "c++": "cpp", "hpp": "cpp", "hh": "cpp", "hxx": "cpp", "c": "c", "h": "c",
             "js": "javascript", "mjs": "javascript", "cjs": "javascript", "jsx": "jsx", "ts": "typescript",
             "mts": "typescript", "cts": "typescript", "tsx": "tsx", "py": "python", "pyi": "python", "md": "markdown",
             "markdown": "markdown", "json": "json", "html": "markup", "htm": "markup", "xml": "markup", "svg": "markup",
             "plist": "markup", "storyboard": "markup", "xib": "markup", "css": "css", "yml": "yaml", "yaml": "yaml",
             "sh": "bash", "bash": "bash", "zsh": "bash"}
NAMES = {"gemfile": "ruby", "rakefile": "ruby", "podfile": "ruby", "fastfile": "ruby", "brewfile": "ruby"}
INTERPRETERS = {"sh": "bash", "bash": "bash", "zsh": "bash", "python": "python", "python3": "python", "ruby": "ruby",
                "node": "javascript"}
PRISM_NAMES = ["bash", "c", "cpp", "csharp", "css", "java", "javascript", "json", "jsx", "kotlin", "markdown", "markup",
               "php", "python", "ruby", "swift", "tsx", "typescript", "yaml"]
# The files of the fifth commit of the page of ColorTest (make_color_page). big.js gets its text from color_limit().
COLOR_FILES = {"doc.py": b'def f():\n    """One.\n    Two.\n    """\n    return 1\n',
               "crlf.py": b'x = 1\r\ny = "a"\r\n',
               "tool": b'#!/usr/bin/env python3\nprint("hi")\n',
               "hook": b"#!/bin/sh\necho hi\n",
               "Gemfile": b'gem "rails"\n',
               "odd.constructor": b"x = 1\n",
               "view.py": b"@property\ndef name(self):\n    return 1\n",
               "widget.java": b'@Override\npublic String toString() { return "x"; }\n'}
BIG_LINE = "var a = 1;\n"
HUGE_LINE = "var a = " + "1 + " * 24 + "1;\n"  # 107 characters: zz-huge.js has few rows, thus the page shows it quickly


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def page_data(path):
    return json.loads(re.search(r'<script type="application/json" id="review">(.*?)</script>', read(path), re.S).group(1))


def write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def page_with_script(page_path, name, script):
    """Make the template of a skill whose page also runs `script` after its own scripts, and the page that `build`
    of that skill writes for the data of the page at `page_path`. The two files go into the folder of that page.
    Return the path of the template and the path of the page."""
    folder = os.path.dirname(page_path)
    template, page = os.path.join(folder, name + "-template.html"), os.path.join(folder, name + ".html")
    write(template, read(review_page.TEMPLATE).replace("</body>", "<script>" + script + "</script>\n</body>", 1))
    with mock.patch.object(review_page, "TEMPLATE", template):
        write(page, review_page.page_text(page_data(page_path)))
    return template, page


def check_page_with(template, page):
    """Run check_page.py on `page`, with the file `template` as the template of the skill. check_page.py opens only
    a page that `build` writes. Thus the test of a page with a different script also gives the scripts a different
    template: the page is then the page that `build` writes from that template."""
    code = ("import runpy, sys; sys.path.insert(0, %r); import review_page; review_page.TEMPLATE = %r;"
            " sys.argv = ['check_page.py', %r]; runpy.run_path(%r, run_name='__main__')" % (HERE, template, page, CHECK_PAGE))
    return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)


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


def stored(version, marks):
    """A script that stores marks for a version of the fixture page, under the localStorage key of the page."""
    return "localStorage.setItem(%s, %s);\n" % (json.dumps("walkthrough:fixture:v%d" % version), json.dumps(json.dumps(marks)))


def two_changes_in_one_step(review):
    """The fixture review with the two parts of app.py in step 1 of c1, and without step 2."""
    c1 = review["sections"][0]
    c1["steps"][0]["parts"] = ["p1", "p2"]
    del c1["steps"][1]


def color_limit():
    """The number of characters above which a file of the page has no colors (COLOR_LIMIT in the template)."""
    return int(re.search(r"const COLOR_LIMIT = (\d+);", read(review_page.TEMPLATE)).group(1))


def big_js():
    """The text of big.js: lines of BIG_LINE, with more than color_limit() characters when the panel joins its rows."""
    return BIG_LINE * ((color_limit() + 1) // len(BIG_LINE) + 1)


def line_limit():
    """The number of characters of one line above which a file of the page has no colors (LINE_LIMIT in the template)."""
    return int(re.search(r"const LINE_LIMIT = (\d+);", read(review_page.TEMPLATE)).group(1))


def wide_md():
    """The text of wide.md: a title, and one line with one character more than line_limit()."""
    return "# Wide\n\n" + "x" * (line_limit() + 1) + "\n"


def huge_js():
    """The text of zz-huge.js: lines of HUGE_LINE, with more than LATER_LIMIT characters when the panel joins its rows."""
    return HUGE_LINE * ((LATER_LIMIT + 1) // len(HUGE_LINE) + 1)


def make_color_page(tmp):
    """The fixture review with a fifth commit that adds COLOR_FILES, big.js, wide.md, and zz-huge.js: section c5, with
    one step for each file in the sequence of their sorted names (Gemfile c5.s1, big.js c5.s2, … tool c5.s7,
    view.py c5.s8, wide.md c5.s9, widget.java c5.s10, zz-huge.js c5.s11). A sixth commit changes the first line of
    big.js: section c6, with the step c6.s1. Return the built page."""
    shas, folder = fixture.make_review(tmp)
    files = dict(COLOR_FILES, **{"big.js": big_js().encode(), "wide.md": wide_md().encode(),
                                 "zz-huge.js": huge_js().encode()})
    for path, data in files.items():
        with open(os.path.join(shas["repo"], path), "wb") as f:
            f.write(data)
    fixture.run_git(shas["repo"], "add", "-A")
    fixture.run_git(shas["repo"], "commit", "--quiet", "-m", "Add files for the colors")
    review = review_file.load(folder)
    review_file.update(review, shas["repo"])
    review["sections"][4].update(steps=[{"id": "c5.s%d" % n, "file": path, "parts": ["p1"], "text": "Step c5.s%d." % n}
                                        for n, path in enumerate(sorted(files), 1)], next=len(files) + 1)
    with open(os.path.join(shas["repo"], "big.js"), "wb") as f:
        f.write(big_js().replace(BIG_LINE, "var b = 2;\n", 1).encode())
    fixture.run_git(shas["repo"], "commit", "--quiet", "-am", "Change the first line of big.js")
    review_file.update(review, shas["repo"])
    review["sections"][5].update(steps=[{"id": "c6.s1", "file": "big.js", "parts": ["p1"], "text": "Step c6.s1."}], next=2)
    review_file.save(folder, review)
    return review_page.build(folder)[0]


# The files of the fifth commit of the page of MoreColorTest (make_more_color_page)
MORE_COLOR_FILES = {
    "conf.yml": b'name: demo\nempty: null\nflag: true\ncount: 3\ntext: "a string"\n',
    "data.json": b'{"name": "demo", "none": null}\n',
    "front.md": b"---\ntitle: A page\ndraft: true\n---\n\n# Title\n",
    "page.phtml": b'<p class="x">if and else are words here</p>\n<?php if ($a): ?>\n<b>yes</b>\n<?php endif; ?>\n<br>\n',
    "plain.php": b"<?php\nclass A {\n    public function f() { return 1; }\n}\n",
    "view.jsx": b'function App() {\n  return <div className="a">if this is text, return the new class</div>;\n}\n',
    # Texts for which the hooks of Prism give incorrect pieces: each file has code after the text
    "view.tsx": b"function App(): JSX.Element {\n  return <p>Select a new password</p>;\n}\nexport function count(): number {\n  return 1;\n}\n",
    "with-attribute.tsx": b'export function List() {\n  return (\n    <Table\n      renderEmpty={() => {\n        const message = <p>Add a new item</p>;\n        return wrap(message, 3, "empty");\n      }}\n    />\n  );\n}\n',
    "with-braces.jsx": b'export function Form() {\n  return (\n    <form className="form">\n      <button type="submit" className="primary" onClick={() => { if (ok) { save({id: 1}); } }}>\n        Save\n      </button>\n    </form>\n  );\n}\n',
    "with-cancel.tsx": b'const list = (\n  <ul>\n    <li>{count < 3 ? "few" : "many"}</li>\n    {items.map((item) => (\n      <b key={item}>{item}</b>\n    ))}\n  </ul>\n);\nconst label = "a" + 1;\nexport const total = label.length;\nconst more = {\n  item: <ul style={{a: {b: {c: 1}}}}><li style={{a: {b: {c: 1}}}}>x</li></ul>,\n};\n',
    "with-compare.tsx": b'export function List() {\n  const list = (\n    <ul>\n      <li>{count < 3 ? "few" : "many"}</li>\n      {items.map((item) => (\n        <b key={item}>{item}</b>\n      ))}\n    </ul>\n  );\n  const label = "a" + 1;\n  const more = { size: total < 3 ? 1 : 2 };\n  return wrap(list, label, more);\n}\n\nexport const pick = (value) => (value);\n',
    "with-error.php": b"<?\n$a = 'no end;\nfunction f() { return 1; }\n",
    "with-generic.tsx": b'const items = useState<string[]>([]);\nexport function App(): JSX.Element {\n  return <p>if this is text for you</p>;\n}\n',
    "with-heredoc.php": b"<?php\n$text = <<<EOT\nIt's here\nEOT;\nfunction f() { return 1; }\n",
    "with-nested.tsx": b'export function Box() {\n  return (\n    <section>\n      <div>{open ? <div onClick={() => { if (ok) { save({id: 1}); } }}>Save</div> : null}</div>\n    </section>\n  );\n}\n',
    "with-no-end.jsx": b'const a = <p>Select a password;\nexport function count() {\n  return 1;\n}\n',
    "with-php.jsx": b'function App() {\n  return <p title="<<< and <?=">if this is new text</p>;\n}\n',
    "with-quotes.jsx": b"function App() {\n  return <div><b>Don't</b> and <i>can't</i></div>;\n}\nexport function count() {\n  return 1;\n}\n",
    "with-same.tsx": b'const list = (\n  <div>\n    <div>{count < 3 ? "few" : "many"}</div>\n    {items.map((item) => (\n      <b key={item}>{item}</b>\n    ))}\n  </div>\n);\nconst label = "a" + 1;\nexport const total = label.length;\nconst more = {\n  item: <div style={{a: {b: {c: 1}}}}>x</div>,\n};\n',
    "with-style.jsx": b'export function Page() {\n  return (\n    <div>\n      <style>{`.box { color: red; }`}</style>\n      <p>It is new</p>\n    </div>\n  );\n}\n',
    "with-tag.tsx": b'export function Menu() {\n  return (\n    <ul className="menu">\n      <li><a href="/home" className="link">Home</a></li>\n    </ul>\n  );\n}\n',
    "with-tags.jsx": b'const a = <><a><b><a>x</a></b> if this is new<br /></a></>;\n',
    "with-two.tsx": b'export function Add() {\n  return <button>Add new item</button>;\n}\n\nexport function Save() {\n  const count = 1;\n  return <button onClick={() => { if (ok) { save({id: 1}); } }}>Save</button>;\n}\n',
    "with-type.tsx": b"const pick = <T extends object>(value: T) => value;\nexport const count: number = 1;\n",
    "with-xml.php": b'<?php\n$xml = <<<XML\n<?xml version="1.0"?>\nXML;\nfunction f() { return 1; }\n',
}


def large_phtml():
    """The text of zz-large.phtml: the first two lines of page.phtml again and again, with more than color_limit()
    characters when the panel joins its rows."""
    lines = b"".join(MORE_COLOR_FILES["page.phtml"].split(b"\n", 2)[:2]).decode().replace("?>", "?>\n").replace("</p>", "</p>\n")
    return lines * ((color_limit() + 1) // len(lines) + 1)


def make_more_color_page(tmp):
    """The fixture review with a fifth commit that adds MORE_COLOR_FILES and zz-large.phtml: section c5, with one step
    for each file in the sequence of their sorted names (conf.yml c5.s1, data.json c5.s2, front.md c5.s3,
    page.phtml c5.s4, plain.php c5.s5, view.jsx c5.s6, view.tsx c5.s7, with-attribute.tsx c5.s8, with-braces.jsx c5.s9,
    with-cancel.tsx c5.s10, with-compare.tsx c5.s11, with-error.php c5.s12, with-generic.tsx c5.s13, with-heredoc.php c5.s14,
    with-nested.tsx c5.s15, with-no-end.jsx c5.s16, with-php.jsx c5.s17, with-quotes.jsx c5.s18, with-same.tsx c5.s19,
    with-style.jsx c5.s20, with-tag.tsx c5.s21, with-tags.jsx c5.s22, with-two.tsx c5.s23, with-type.tsx c5.s24,
    with-xml.php c5.s25, zz-large.phtml c5.s26).
    Return the built page."""
    shas, folder = fixture.make_review(tmp)
    files = dict(MORE_COLOR_FILES, **{"zz-large.phtml": large_phtml().encode()})
    for path, data in files.items():
        with open(os.path.join(shas["repo"], path), "wb") as f:
            f.write(data)
    fixture.run_git(shas["repo"], "add", "-A")
    fixture.run_git(shas["repo"], "commit", "--quiet", "-m", "Add more files for the colors")
    review = review_file.load(folder)
    review_file.update(review, shas["repo"])
    review["sections"][4].update(steps=[{"id": "c5.s%d" % n, "file": path, "parts": ["p1"], "text": "Step c5.s%d." % n}
                                        for n, path in enumerate(sorted(files), 1)], next=len(files) + 1)
    review_file.save(folder, review)
    return review_page.build(folder)[0]


def css_variables(template, dark):
    """The colors "#rrggbb" of the CSS variables of the light :root (or of the dark :root) of the template."""
    if dark:
        block = re.search(r"@media \(prefers-color-scheme: dark\) \{\s*:root \{(.*?)\}", template, re.S).group(1)
    else:
        block = re.search(r"^:root \{(.*?)^\}", template, re.S | re.M).group(1)
    return dict(re.findall(r"(--[\w-]+):\s*(#[0-9a-fA-F]{6})\b", block))


def contrast(a, b):
    """The WCAG 2 contrast ratio of two colors "#rrggbb"."""
    light, dark = sorted((luminance("rgb(%d, %d, %d)" % tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))) for c in (a, b)),
                         reverse=True)
    return (light + 0.05) / (dark + 0.05)


class TemplateTest(unittest.TestCase):
    def test_the_template_loads_nothing(self):
        self.assertEqual(LOAD.findall(read(review_page.TEMPLATE)), [])

    def test_the_built_page_loads_nothing(self):
        # The page has the code of Prism, which the template does not have.
        with tempfile.TemporaryDirectory() as tmp:
            html = read(fixture.make_page(os.path.realpath(tmp))[2])
        self.assertIn('<script id="prism" data-manual>/*! Prism %s: ' % make_prism.VERSION, html)
        self.assertEqual(LOAD.findall(html), [])

    def test_the_colors_have_contrast(self):
        # Each color of the code has 4.5:1 (WCAG AA) on the three backgrounds of the panel in its mode: the code, the
        # added lines of the step, and the removed lines.
        template = read(review_page.TEMPLATE)
        groups = ["--syn-comment", "--syn-keyword", "--syn-string", "--syn-constant", "--syn-function", "--syn-type", "--syn-tag"]
        for dark in (False, True):
            colors = css_variables(template, dark)
            for name in groups:
                for background in ("--code-bg", "--hl", "--removed"):
                    with self.subTest(dark=dark, color=name, background=background):
                        self.assertIn(name, colors)
                        self.assertGreaterEqual(contrast(colors[name], colors[background]), 4.5)

    def test_the_language_tables(self):
        template = read(review_page.TEMPLATE)
        for name, table in (("LANGUAGES", LANGUAGES), ("NAMES", NAMES), ("INTERPRETERS", INTERPRETERS)):
            with self.subTest(name):
                found = re.search(r"const %s = (\{.*?\});" % name, template, re.S)
                self.assertIsNotNone(found, "no table %s in the template" % name)
                self.assertEqual(json.loads(found.group(1)), table)


class CheckPageCommandTest(unittest.TestCase):
    """check_page.py before it starts a browser. These tests do not use Playwright."""

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.tmp = os.path.realpath(tmp.name)
        cls.page_path = fixture.make_page(os.path.join(cls.tmp, "fixture"))[2]

    def without_playwright(self, page):
        """Run check_page.py on `page`. None in sys.modules makes the import of Playwright fail, as on a computer
        without it: the script cannot start a browser."""
        code = ("import runpy, sys; sys.modules['playwright'] = None; sys.argv = ['check_page.py', %r];"
                " runpy.run_path(%r, run_name='__main__')" % (page, CHECK_PAGE))
        return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)

    def test_check_page_needs_playwright(self):
        result = self.without_playwright(self.page_path)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("Playwright", result.stderr)

    def test_check_page_does_not_open_a_file_that_build_did_not_write(self):
        # check_page.py has a rule in `allowed-tools`, so Claude Code does not get the approval of the user for it. A
        # file of a repository that is not from `build` can have a script that reads files and uses the network. Thus
        # the script must stop for each file that is not the text that `build` writes, before it starts a browser:
        # exit code 1 and one line, also on a computer without Playwright (which gives exit code 2 for a page).
        page = read(self.page_path)
        block = '<script type="application/json" id="review">%s</script>'
        files = {
            "one more script": page.replace("</body>", "<script>document.title = 'x';</script>\n</body>", 1),
            "a different rule of CSS": page.replace("--cut: #e0262f;", "--cut: #e0262e;", 1),
            "a different title": page.replace("<title>Walkthrough: fixture v1</title>", "<title>Walkthrough</title>", 1),
            "a space in the data": page.replace('id="review">{', 'id="review">{ ', 1),
            "a second block of data": page.replace("</body>", block % "{}" + "\n</body>", 1),
            "a new line at the end": page + "\n",
            "no block of data": "<!DOCTYPE html>\n<html><body><script>document.title = 'x';</script></body></html>\n",
            "data that is not JSON": "<!DOCTYPE html>\n" + block % "{not JSON",
            "data that is a list": "<!DOCTYPE html>\n" + block % "[1, 2]",
            "data with no name": "<!DOCTYPE html>\n" + block % '{"version": 1, "sections": []}',
            "data with too many levels": "<!DOCTYPE html>\n" + block % ("[" * 200000 + "]" * 200000),
            "no text": "",
        }
        paths = {}
        for n, (name, text) in enumerate(files.items(), 1):
            self.assertNotEqual(text, page, name)
            paths[name] = os.path.join(self.tmp, "file-%d.html" % n)
            write(paths[name], text)
        paths["bytes that are not UTF-8"] = os.path.join(self.tmp, "bytes.html")
        with open(paths["bytes that are not UTF-8"], "wb") as f:
            f.write(page.encode("utf-8").replace(b"<title>", b"<title>\xff", 1))
        paths["a folder"] = self.tmp
        paths["no file"] = os.path.join(self.tmp, "none.html")
        for name, path in paths.items():
            with self.subTest(name):
                self.assertIsNone(check_page.own_page(path))
                result = self.without_playwright(path)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (1, check_page.NOT_A_PAGE % path + "\n", ""))

    def test_the_first_piece_of_a_part_removes_its_lines(self):
        # Page data with one part that removes two lines and adds three lines, in two steps. The piece with the first
        # added line also removes the lines, as on the page (stepView in the template). The result of `expected` is
        # the lines of the file, the highlighted lines, and the removed lines.
        data = {"texts": ["a\nb\r\nc\nd\n"], "sections": [{"id": "c1", "files": {"a.txt": {
            "start": {"text": 0}, "parts": [{"at": 1, "del": 2, "add": ["B\n", "C\n", "D\n"]}]}},
            "steps": [{"id": "c1.s1", "file": "a.txt", "n": 1, "pieces": [[0, 0, 2]]},
                      {"id": "c1.s2", "file": "a.txt", "n": 2, "pieces": [[0, 2, 3]]}]}]}
        section = data["sections"][0]
        self.assertEqual(check_page.expected(data, section, section["steps"][0]), (["a", "B", "C", "d"], ["B", "C"], ["b", "c"]))
        self.assertEqual(check_page.expected(data, section, section["steps"][1]), (["a", "B", "C", "D", "d"], ["D"], []))

    def test_the_removed_lines_of_the_steps_of_the_fixture_page(self):
        data = page_data(self.page_path)
        removed = {step["id"]: check_page.expected(data, section, step)[2]
                   for section in data["sections"] for step in section["steps"]}
        self.assertEqual({item: lines for item, lines in removed.items() if lines},
                         {"c1.s1": ["    return 1"], "c3.s5": ["two two\x0c\tthree"], "c3.s6": ["x", "y", "z"],
                          "c3.s8": ["<html>"], "c3.s10": ["b"], "c4.s1": ["    return 13"]})

    def test_own_page_gives_the_data_of_each_page_that_build_writes(self):
        pages = {"the fixture page": self.page_path}
        makers = {"a page with renamed files": lambda tmp: fixture.make_rename_page(tmp)[2],
                  "a page with the history of a path": lambda tmp: fixture.make_path_history_page(tmp)[2],
                  "a page with long paths": fixture.make_long_path_page,
                  "a page with alternatives": lambda tmp: fixture.with_options(fixture.make_page(tmp)[1])}
        for n, (name, make) in enumerate(makers.items(), 1):
            tmp = os.path.join(self.tmp, "page-%d" % n)
            os.makedirs(tmp)
            pages[name] = make(tmp)
        for name, path in pages.items():
            with self.subTest(name):
                self.assertEqual(check_page.own_page(path), page_data(path))


@unittest.skipUnless(sync_playwright, "Playwright is not installed")
class PageTest(unittest.TestCase):
    """The browser and the fixture page, for the tests below. A class below has its tests in Chromium. A class at the
    end of this file has the same tests in WebKit (ENGINE). It does not have the tests of check_page.py
    (test_check_page…), because that script has its own browser."""
    ENGINE = "chromium"  # the browser: chromium or webkit
    LAUNCH = {}  # the options of the browser

    def __init_subclass__(cls, **options):
        super().__init_subclass__(**options)
        if cls.ENGINE != "chromium":
            for name in dir(cls):
                if name.startswith("test_check_page"):
                    setattr(cls, name, None)  # the loader of unittest takes only the names of functions

    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.addClassCleanup(cls.playwright.stop)
        try:
            cls.browser = getattr(cls.playwright, cls.ENGINE).launch(**cls.LAUNCH)
        except Exception as e:
            raise unittest.SkipTest("%s does not start: %s" % (cls.ENGINE, str(e).split("\n")[0]))
        cls.addClassCleanup(cls.browser.close)
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.shas, cls.folder, cls.page_path = fixture.make_page(os.path.realpath(tmp.name))
        cls.data = page_data(cls.page_path)

    def open(self, path=None, size=WIDE, on=None, errors=None, before=None, **profile):
        """Open the fixture page, or the page at `path`, in a new browser profile. `on` maps page events to handlers
        that listen from the start, and `before` is a script that runs before the scripts of the page. A script error
        fails the test, unless the test gives a list `errors` that collects the script errors for its own checks."""
        if self.ENGINE == "webkit" and "permissions" in profile:  # WebKit does not know the permissions of the clipboard
            profile = dict(profile, permissions=[name for name in profile["permissions"] if not name.startswith("clipboard-")])
        context = self.browser.new_context(viewport={"width": size[0], "height": size[1]}, **{"reduced_motion": "reduce", **profile})
        self.addCleanup(context.close)
        page = context.new_page()
        page.set_default_timeout(4000)
        if self.ENGINE == "webkit":
            page.add_init_script(PAGE_CLIPBOARD)  # before the script `before`, which can replace its functions
        if errors is None:
            errors = []
            self.addCleanup(lambda: self.assertEqual(errors, [], "script errors"))
        page.on("pageerror", lambda e: errors.append(str(e)))
        for event, handler in (on or {}).items():
            page.on(event, handler)
        if before:
            page.add_init_script(before)
        page.goto("file://" + os.path.abspath(path or self.page_path))
        if self.ENGINE == "webkit" and not page.evaluate(PAGE_CLIPBOARD_ON):
            self.fail("PAGE_CLIPBOARD is not in the page: the test can write to the clipboard of the computer")
        return page

    def show(self, page, item_id):
        """Select an item in the dropdown, so that it becomes the current item."""
        page.select_option("#jump", item_id)

    def tab(self, page, back=False):
        """Press the key that moves the focus to the next element, or to the element before (`back`): the Tab key.
        In Safari on macOS, Tab goes only to the text boxes and the lists, and Option+Tab goes to each element."""
        key = "Shift+Tab" if back else "Tab"
        page.keyboard.press("Alt+" + key if self.ENGINE == "webkit" and sys.platform == "darwin" else key)

    def on(self, page, selector, item_id, *rest):
        """Show the item if it is not the current item, then click `selector % (item_id, *rest)` in it."""
        if self.current(page) != item_id:
            self.show(page, item_id)
        page.click(selector % ((item_id,) + rest))

    def visible_items(self, page):
        """The IDs of the items that the page shows."""
        return page.eval_on_selector_all("article.item", "items => items.filter(e => e.getClientRects().length).map(e => e.dataset.id)")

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

    def mark(self, page, item_id):
        return page.evaluate(MARK, item_id)

    def counts(self, page):
        """The numbers in the header: approved, disapproved, and open."""
        return tuple(int(page.text_content(f'#counts [data-count="{name}"]')) for name in ("approved", "disapproved", "open"))

    def send(self, page, button="#send"):
        """Click Send, or a different button that sends, wait until the page has tried to copy the answers, and
        return their text."""
        page.click(button)
        page.wait_for_function("document.getElementById('sent-status').textContent !== ''")
        return page.input_value("#answers")

    def finish(self, page, item_id):
        """Click "Submit and end walkthrough" of an item, and return the text of the answers, as `send`."""
        return self.send(page, FINISH % item_id)

    def close_answers(self, page):
        """Press Escape in the Send dialog, and wait until the dialog is closed. WebKit can close it a moment after
        the key (91 ms at most in 60 measurements), when the next command of the test is in the page."""
        page.keyboard.press("Escape")
        page.wait_for_function("!document.getElementById('sent').open")

    def answers(self, *lines):
        """The answers text of the page: the first line, which ends with the build of the page and the check value
        of `lines`, then `lines`."""
        return "walkthrough-answers fixture branch v%d %s %s\n" % (
            self.data["version"], self.data["build"], review_answers.check_value(lines)) + "".join(line + "\n" for line in lines)

    def item_hash(self, item_id):
        items = [self.data["branch"]] + [i for s in self.data["sections"] for i in s["steps"] + [s["commit"]]]
        return next(i["hash"] for i in items if i["id"] == item_id)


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

    def test_removed_lines_show_below_their_mark(self):
        page = self.open()
        self.show(page, "c1.s1")
        cut = page.locator("#code-lines button.cut")
        self.assertEqual((cut.count(), cut.get_attribute("data-lines"), cut.get_attribute("aria-expanded")), (1, "1", "true"))
        self.assertEqual(page.eval_on_selector_all(REMOVED, TEXTS), ["    return 1"])
        self.assertTrue(cut.evaluate("b => b.nextElementSibling.matches('.removed')"
                                     " && b.nextElementSibling.nextElementSibling.matches('.ln.hl')"),
                        "the removed line is not between the mark and the highlighted line")
        cut.click()
        self.assertEqual((page.locator(REMOVED).count(), cut.get_attribute("aria-expanded")), (0, "false"),
                         "a click on the mark hides its removed lines")
        self.assertTrue(cut.evaluate("b => b.nextElementSibling.matches('.ln.hl')"))
        cut.click()
        self.assertEqual((page.eval_on_selector_all(REMOVED, TEXTS), cut.get_attribute("aria-expanded")), (["    return 1"], "true"))
        self.show(page, "c3.s6")  # old.txt: the commit removes the file
        self.assertIn("File removed", page.text_content("#code-file"))
        self.assertEqual(page.locator('#code-lines button.cut[data-lines="3"]').count(), 1)
        self.assertEqual(page.locator("#code-lines .ln").count(), 0)
        self.assertEqual(page.eval_on_selector_all(REMOVED, TEXTS), ["x", "y", "z"])

    def test_the_switch_hides_the_removed_lines(self):
        page = self.open()
        self.show(page, "c1.s1")
        self.assertEqual((page.is_visible(SWITCH), page.get_attribute(SWITCH, "aria-pressed"), page.text_content(SWITCH)),
                         (True, "true", "Removed lines"))
        self.assertEqual(page.get_by_role("button", name="Removed lines", exact=True, pressed=True).count(), 1)
        page.click(SWITCH)
        self.assertEqual((page.get_attribute(SWITCH, "aria-pressed"), page.locator(REMOVED).count()), ("false", 0))
        cut = page.locator("#code-lines button.cut")
        self.assertEqual((cut.count(), cut.get_attribute("aria-expanded")), (1, "false"), "the mark stays")
        self.show(page, "c3.s6")
        self.assertEqual(page.locator(REMOVED).count(), 0, "the next view starts from the switch")
        page.click("#code-lines button.cut")
        self.assertEqual(page.locator(REMOVED).count(), 3, "a mark shows its own lines")
        self.assertEqual(page.get_attribute(SWITCH, "aria-pressed"), "false", "a mark does not change the switch")
        page.click(SWITCH)
        self.assertEqual((page.get_attribute(SWITCH, "aria-pressed"), page.locator(REMOVED).count()), ("true", 3),
                         "the switch does not show the lines of an open mark a second time")
        self.show(page, "c1.s1")
        self.assertEqual(page.eval_on_selector_all(REMOVED, TEXTS), ["    return 1"])

    def test_a_view_without_removed_lines_has_no_switch(self):
        page = self.open()
        for item_id in ("branch", "c1.s2", "c1", "c3.s4"):  # the branch, a step that only adds lines, a commit, a binary file
            with self.subTest(item_id):
                self.show(page, item_id)
                self.assertEqual(page.locator("#code-lines button.cut").count(), 0)
                self.assertFalse(page.is_visible(SWITCH))
        self.show(page, "c1.s1")
        self.assertTrue(page.is_visible(SWITCH))

    def test_the_switch_stays_after_a_reload(self):
        page = self.open()
        self.assertIsNone(page.evaluate("localStorage.getItem('walkthrough:removed')"))
        self.show(page, "c1.s1")
        page.click(SWITCH)
        self.assertEqual(page.evaluate("localStorage.getItem('walkthrough:removed')"), "0")
        page.reload()
        self.assertEqual((self.current(page), page.get_attribute(SWITCH, "aria-pressed"), page.locator(REMOVED).count()),
                         ("c1.s1", "false", 0))
        page.goto("file://" + self.variant("other-review", lambda review: None))  # the switch is for all the reviews
        self.show(page, "c1.s1")
        self.assertEqual((page.get_attribute(SWITCH, "aria-pressed"), page.locator(REMOVED).count()), ("false", 0))
        page.click(SWITCH)
        self.assertEqual(page.evaluate("localStorage.getItem('walkthrough:removed')"), "1")
        self.assertEqual(page.locator(REMOVED).count(), 1)

    def test_the_switch_without_storage(self):
        # A browser that cannot keep the state of the switch: the switch operates, with no warning and no script error.
        for name, script in (("no storage", NO_STORAGE), ("full storage", FULL_STORAGE)):
            with self.subTest(name):
                page = self.open(before=script)
                warning = page.is_visible("#store-warning")
                self.show(page, "c1.s1")
                self.assertEqual((page.get_attribute(SWITCH, "aria-pressed"), page.locator(REMOVED).count()), ("true", 1))
                page.click(SWITCH)
                self.assertEqual((page.get_attribute(SWITCH, "aria-pressed"), page.locator(REMOVED).count()), ("false", 0))
                page.click(SWITCH)
                self.assertEqual(page.locator(REMOVED).count(), 1)
                self.assertEqual(page.is_visible("#store-warning"), warning, "the warning is about the marks, not the switch")

    def test_the_switch_keeps_the_change_in_view(self):
        page = self.open(self.variant("two-changes-switch", two_changes_in_one_step))
        self.show(page, "c1.s1")
        page.click("#code-next")
        second = page.locator("#code-lines .ln.hl").nth(1)
        self.assertTrue(second.evaluate(IN_VIEW))
        for pressed in ("false", "true"):
            page.click(SWITCH)
            self.assertEqual(page.get_attribute(SWITCH, "aria-pressed"), pressed)
            self.assertEqual(page.evaluate(ARROWS), ["Change 2 of 2", "false", "true"])
            self.assertTrue(second.evaluate(IN_VIEW))

    def test_the_keys_operate_with_the_focus_on_the_switch(self):
        page = self.open()
        self.show(page, "c1.s1")
        page.focus(SWITCH)
        page.keyboard.press("Enter")
        self.assertEqual((page.get_attribute(SWITCH, "aria-pressed"), page.locator(REMOVED).count()), ("false", 0))
        page.keyboard.press("j")
        self.assertEqual(self.current(page), "c1.s2")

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

    def message_page(self):
        """Build the page of the fixture review with two more commits: a message with lines of 72 and 78 columns
        (c5), and a message of one line of 99 columns (c6). Return the path of the page, and the message of c5."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        shas, folder = fixture.make_review(os.path.realpath(tmp.name))
        body = "Wrap the message\n\n" + "a" * 72 + "\n" + "b" * 78
        for n, message in enumerate((body, "c" * 99), 1):
            with open(os.path.join(shas["repo"], "notes.txt"), "ab") as f:
                f.write(b"\nmore %d" % n)
            fixture.run_git(shas["repo"], "commit", "--quiet", "-am", message)
        review = review_file.load(folder)
        review_file.update(review, shas["repo"])
        for k in (5, 6):
            review["sections"][k - 1].update(steps=[{"id": "c%d.s1" % k, "file": "notes.txt", "parts": ["p1"],
                                                    "text": "Step c%d.s1." % k}], next=2)
        review_file.save(folder, review)
        return review_page.build(folder)[0], body

    def test_a_commit_message_shows_in_the_monospace_font(self):
        # The widths of the window: at 1760 px, the box of the message has its largest width (638 px). At 1536 px,
        # the box has 547 px, and the font of a line of 78 columns is between its two limits.
        path, body = self.message_page()
        page = self.open(path, size=(1760, 1000))
        self.show(page, "c5")
        font = page.eval_on_selector(MESSAGE % "c5", FONT)
        self.assertTrue(font["family"].startswith("ui-monospace"), font["family"])
        self.assertEqual((font["size"], font["lines"]), (13, 4), "the largest size, and no second line end, at 1760 px")
        self.assertEqual(page.text_content(MESSAGE % "c5"), body)
        page.set_viewport_size({"width": 1536, "height": 900})
        font = page.eval_on_selector(MESSAGE % "c5", FONT)
        self.assertEqual(font["lines"], 4, "no second line end at 1536 px")
        self.assertTrue(10.5 < font["size"] < 13, font["size"])
        self.show(page, "c6")  # 99 columns: the size is for 80 columns, and the line continues on a second line
        long = page.eval_on_selector(MESSAGE % "c6", FONT)
        self.assertEqual((long["family"], long["lines"]), (font["family"], 2))
        self.assertAlmostEqual(long["size"], font["size"] * 78 / 80, places=2)
        self.show(page, "c1")  # a short message: the largest size
        self.assertEqual(page.eval_on_selector(MESSAGE % "c1", FONT)["size"], 13)
        page.set_viewport_size({"width": 1200, "height": 900})  # a box of 406 px: the smallest size for 80 columns
        self.show(page, "c6")
        self.assertEqual(page.eval_on_selector(MESSAGE % "c6", FONT)["size"], 10.5)

    def test_a_line_of_a_message_continues_only_with_the_smallest_font(self):
        # The longest line of the message of c5 has 78 columns. The page gives it a second line end only when the font
        # has its smallest size: then the box of the message is too narrow for the line. The fonts of the browsers
        # have different widths: SF Mono, the font of Safari, is wider than Menlo, the font of Chrome on macOS.
        page = self.open(self.message_page()[0], size=(700, 900))
        self.show(page, "c5")
        found, sizes = [], set()
        for width in range(700, 1901, 25):
            page.set_viewport_size({"width": width, "height": 900})
            font = page.eval_on_selector(MESSAGE % "c5", FONT)
            sizes.add(font["size"])
            if font["lines"] != 4 and font["size"] > 10.5:
                found.append((width, font["size"], font["lines"]))
        self.assertEqual(found, [], "the widths of the window where a smaller font keeps the line on one line")
        self.assertEqual((min(sizes), max(sizes)), (10.5, 13), "the widths give the smallest size and the largest size")

    def test_only_the_current_item_shows(self):
        page = self.open()
        self.assertEqual(self.visible_items(page), ["branch"])
        self.show(page, "c2.s2")
        self.assertEqual(self.visible_items(page), ["c2.s2"])
        self.assertEqual(page.eval_on_selector_all(
            "section.commit h2", "h => h.filter(e => e.getClientRects().length).map(e => e.textContent)"),
            ["Commit 2 of 4: Add a big test file and a script tag"])
        self.assertEqual(page.input_value("#jump"), "c2.s2")

    def test_the_dropdown_lists_all_items(self):
        page = self.open()
        self.assertEqual(page.get_attribute("#jump", "aria-label"), "Go to an item")
        self.assertEqual(page.eval_on_selector_all("#jump option", "o => o.map(e => e.value)"),
                         review_file.item_ids(review_file.load(self.folder)))
        self.assertEqual(page.eval_on_selector_all("#jump optgroup", "g => g.map(e => e.label)"), [
            "Commit 1 of 4: Change app.py in two places", "Commit 2 of 4: Add a big test file and a script tag",
            "Commit 3 of 4: Change the logo, the notes, and other files", "Commit 4 of 4: Change app.py after the merge"])
        self.assertEqual(page.text_content("#jump > option"), "Branch · feature · open")
        self.assertEqual(page.text_content('#jump option[value="c2.s3"]'), "Step 3 of 3 · page.html · open")
        self.assertEqual(page.text_content('#jump option[value="c1"]'), "Commit 1 of 4 · %s · open" % self.shas["c1"][:7])
        self.on(page, APPROVE, "c1.s1")
        self.assertEqual(page.text_content('#jump option[value="c1.s1"]'), "Step 1 of 2 · app.py · approved")

    def test_a_new_item_starts_at_the_top(self):
        page = self.open(size=(800, 600))
        self.show(page, "c1.s1")
        page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
        self.assertGreater(page.evaluate("scrollY"), 0, "the test needs a page that scrolls")
        self.show(page, "c1.s2")
        self.assertEqual(page.evaluate("scrollY"), 0)

    def test_the_page_opens_at_the_first_item_that_is_not_approved(self):
        items = [self.data["branch"]] + [i for s in self.data["sections"] for i in s["steps"] + [s["commit"]]]

        def approve_all_but_the_last(review):
            review["items"] = {i["id"]: {"thread": [{"version": 1, "answer": "ok", "hash": i["hash"]}]} for i in items[:-1]}
        page = self.open(self.variant("approved", approve_all_but_the_last))
        settle(page)
        self.assertEqual(self.current(page), "c4")
        self.assertEqual(page.evaluate("scrollY"), 0)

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
        self.assertEqual(page.input_value("#jump"), "c1.s1", "the dropdown shows the item that the page shows")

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

    def test_the_arrows_go_through_the_changes(self):
        page = self.open(self.variant("two-changes", two_changes_in_one_step))
        self.assertFalse(page.is_visible("#code-nav"), "the branch item has no changes")
        self.show(page, "c4.s1")
        self.assertFalse(page.is_visible("#code-nav"), "a step with one change")
        self.show(page, "c1.s1")
        self.assertTrue(page.is_visible("#code-nav"))
        self.assertEqual(page.evaluate(ARROWS), ["Change 1 of 2", "true", "false"])
        self.assertEqual(page.get_by_role("group", name="Changes", exact=True).count(), 1)
        for name, arrow in (("Previous change", "#code-prev"), ("Next change", "#code-next")):
            self.assertEqual(page.get_by_role("button", name=name, exact=True).count(), 1)
            self.assertEqual(page.get_attribute(arrow, "title"), name)
        rows = page.locator("#code-lines .ln.hl")
        first, second = rows.nth(0), rows.nth(1)
        self.assertFalse(second.evaluate(IN_VIEW))
        page.click("#code-next")
        self.assertEqual(page.evaluate(ARROWS), ["Change 2 of 2", "false", "true"])
        self.assertTrue(second.evaluate(IN_VIEW))
        top = page.evaluate(SCROLL_TOP)
        page.click("#code-next", force=True)  # grey: force, because Playwright waits for an aria-disabled button
        self.assertEqual((page.evaluate(ARROWS), page.evaluate(SCROLL_TOP)), (["Change 2 of 2", "false", "true"], top),
                         "no jump from the last change to the first")
        page.click("#code-prev")
        self.assertEqual(page.evaluate(ARROWS), ["Change 1 of 2", "true", "false"])
        self.assertTrue(first.evaluate(IN_VIEW))
        page.click("#code-prev", force=True)
        self.assertEqual(page.evaluate(ARROWS), ["Change 1 of 2", "true", "false"])
        page.click("#code-next")
        self.show(page, "c4.s1")
        self.assertFalse(page.is_visible("#code-nav"), "the arrows hide again after a step with two changes")
        self.show(page, "c1.s1")
        self.assertEqual(page.evaluate(ARROWS), ["Change 1 of 2", "true", "false"], "a new view starts at change 1")
        self.assertTrue(first.evaluate(IN_VIEW))

    def test_a_grey_arrow_keeps_the_focus(self):
        page = self.open(self.variant("two-changes-keys", two_changes_in_one_step))
        self.show(page, "c1.s1")
        page.focus("#code-next")
        page.keyboard.press("Enter")
        self.assertEqual(page.evaluate(ARROWS), ["Change 2 of 2", "false", "true"])
        self.assertEqual(page.evaluate("document.activeElement.id"), "code-next", "the arrow keeps the focus when it becomes grey")
        page.keyboard.press("Enter")
        page.keyboard.press("Space")
        self.assertEqual(page.evaluate(ARROWS), ["Change 2 of 2", "false", "true"], "Enter and Space on a grey arrow")
        self.tab(page, back=True)
        self.assertEqual(page.evaluate("document.activeElement.id"), "code-prev")
        page.keyboard.press("Enter")
        self.assertEqual(page.evaluate(ARROWS), ["Change 1 of 2", "true", "false"])
        self.assertEqual(page.evaluate("document.activeElement.id"), "code-prev")

    def test_a_grey_arrow_dims_only_its_icon(self):
        # A grey arrow keeps the focus. Thus, its focus ring must keep the full color: only the icon is dim.
        page = self.open(self.variant("two-changes-dim", two_changes_in_one_step))
        self.show(page, "c1.s1")
        page.focus("#code-next")
        page.keyboard.press("Enter")
        self.assertEqual((page.evaluate(ARROWS), page.evaluate("document.activeElement.id")),
                         (["Change 2 of 2", "false", "true"], "code-next"))
        self.assertEqual(page.evaluate(OPACITY, "#code-next"), "1", "the focus ring of a grey arrow keeps its full color")
        self.assertLess(float(page.evaluate(OPACITY, "#code-next svg")), 1, "the icon of a grey arrow is dim")
        self.assertEqual(page.evaluate(OPACITY, "#code-prev svg"), "1", "the icon of an arrow that is not grey")

    def test_the_arrows_in_a_narrow_window(self):
        page = self.open(self.variant("two-changes-narrow", two_changes_in_one_step), size=NARROW)
        self.show(page, "c1.s1")
        page.click("#code-next")
        self.assertEqual((self.current(page), page.evaluate(ARROWS)), ("c1.s1", ["Change 2 of 2", "false", "true"]),
                         "below 900 px the panel is in the item: the arrow must not show the next item")
        page.set_viewport_size({"width": WIDE[0], "height": WIDE[1]})
        page.wait_for_function("document.getElementById('code').parentElement.tagName === 'BODY'")
        self.assertEqual(page.evaluate(ARROWS), ["Change 2 of 2", "false", "true"])
        self.assertTrue(page.locator("#code-lines .ln.hl").nth(1).evaluate(IN_VIEW), "a change of the width keeps the change")

    def test_the_arrows_go_through_three_changes(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        page = self.open(fixture.make_three_changes_page(os.path.realpath(tmp.name)))
        self.show(page, "c1.s1")
        self.assertEqual(page.locator("#code-lines .ln.hl .num").all_text_contents(), ["5", "20", "35"])
        self.assertEqual(page.evaluate(ARROWS), ["Change 1 of 3", "true", "false"])
        page.click("#code-next")
        self.assertEqual(page.evaluate(ARROWS), ["Change 2 of 3", "false", "false"], "the two arrows operate at a change in the middle")
        page.click("#code-next")
        self.assertEqual(page.evaluate(ARROWS), ["Change 3 of 3", "false", "true"])
        self.assertTrue(page.locator("#code-lines .ln.hl").nth(2).evaluate(IN_VIEW))
        page.click("#code-prev")
        page.click("#code-prev")
        self.assertEqual(page.evaluate(ARROWS), ["Change 1 of 3", "true", "false"])
        self.assertTrue(page.locator("#code-lines .ln.hl").nth(0).evaluate(IN_VIEW))

    def test_the_head_of_the_panel_keeps_its_height_with_the_arrows(self):
        # The arrows are higher than the text of the head. Without a minimum height for them, the head was 3.4 px
        # higher for a step with two changes, and the code moved down by that distance.
        page = self.open(self.variant("two-changes-head", two_changes_in_one_step))
        height = "() => document.querySelector('#code .code-head').getBoundingClientRect().height"
        self.show(page, "c4.s1")
        self.assertFalse(page.is_visible("#code-nav"))
        without = page.evaluate(height)
        self.show(page, "c1.s1")
        self.assertTrue(page.is_visible("#code-nav"))
        self.assertEqual(page.evaluate(height), without)

    def test_the_counter_of_the_changes_is_a_status(self):
        # A screen reader reads the text of a status when the text changes. Thus, it tells the new position after
        # an arrow.
        page = self.open(self.variant("two-changes-status", two_changes_in_one_step))
        self.show(page, "c1.s1")
        self.assertEqual(page.get_attribute("#code-count", "role"), "status")
        self.assertEqual(page.get_by_role("status").all_text_contents(), ["Change 1 of 2"])
        page.click("#code-next")
        self.assertEqual(page.get_by_role("status").all_text_contents(), ["Change 2 of 2"])

    def test_an_arrow_has_one_name(self):
        # With the same text in aria-label and in title, a screen reader can read the name two times.
        page = self.open(self.variant("two-changes-name", two_changes_in_one_step))
        self.show(page, "c1.s1")
        for name, arrow in (("Previous change", "#code-prev"), ("Next change", "#code-next")):
            self.assertEqual((page.get_attribute(arrow, "title"), page.get_attribute(arrow, "aria-label")), (name, None))
            self.assertEqual(page.get_by_role("button", name=name, exact=True).count(), 1)

    def test_the_focus_goes_to_the_item_when_its_element_in_the_head_hides(self):
        # An arrow has the focus, and j shows an item with less than two changes: the arrows hide. The focus must
        # not stay on an element that does not show, because then the Tab key starts at the top of the page.
        page = self.open(self.variant("two-changes-focus", two_changes_in_one_step))
        focus = "() => document.activeElement.id || document.activeElement.dataset.id || document.activeElement.tagName"
        for control in ("#code-next", "#code-prev", SWITCH):
            with self.subTest(control):
                self.show(page, "c1.s1")
                page.focus(control)
                page.keyboard.press("j")
                self.assertEqual((self.current(page), page.is_visible(control)), ("c1", False))
                self.assertEqual(page.evaluate(focus), "c1", "the focus is on the item that shows")
                self.tab(page)
                self.assertEqual(page.evaluate("document.activeElement.className"), "approve", "Tab goes on in the item")
        # An element of the head that stays in view keeps the focus: c3.s5 and c3.s6 remove lines.
        self.show(page, "c3.s5")
        page.focus(SWITCH)
        page.keyboard.press("j")
        self.assertEqual((self.current(page), page.is_visible(SWITCH), page.evaluate(focus)), ("c3.s6", True, "code-removed"))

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
        # A page whose panel shows "changed" in its first line: check_page.py prints the differences.
        wrong = ("new MutationObserver(() => { const s = document.querySelector('#code-lines .ln .src');"
                 " if (s && s.textContent !== 'changed') s.textContent = 'changed'; })"
                 ".observe(document.getElementById('code-lines'), {childList: true, subtree: true});")
        result = check_page_with(*page_with_script(self.page_path, "wrong", wrong))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('c1.s1: line 1 is "changed", not "def f1():"\n', result.stdout)
        self.assertNotIn("steps match", result.stdout)

    def removed_of(self, data):
        """The removed lines that each step of the page data must show: the ID of the step, then the lines."""
        found = [(step["id"], check_page.expected(data, section, step)[2])
                 for section in data["sections"] for step in section["steps"]]
        return [(item, lines) for item, lines in found if lines]

    def test_check_page_reports_removed_lines_with_a_different_text(self):
        # A page that shows the text "gone" in each removed line.
        wrong = ("new MutationObserver(() => { for (const s of document.querySelectorAll('#code-lines .removed .src'))"
                 " if (s.textContent !== 'gone') s.textContent = 'gone'; })"
                 ".observe(document.getElementById('code-lines'), {childList: true, subtree: true});")
        result = check_page_with(*page_with_script(self.page_path, "gone", wrong))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(result.stdout, "".join('%s: removed line 1 is "gone", not %s\n' % (item, json.dumps(lines[0]))
                                                for item, lines in self.removed_of(self.data)))
        self.assertIn('c1.s1: removed line 1 is "gone", not "    return 1"\n', result.stdout)
        self.assertIn('c3.s10: removed line 1 is "gone", not "b"\n', result.stdout)

    def test_check_page_reports_removed_lines_that_do_not_show(self):
        # A page that takes each removed line out of the panel. The mark of the removed lines stays.
        wrong = ("new MutationObserver(() => { for (const row of document.querySelectorAll('#code-lines .removed'))"
                 " row.remove(); }).observe(document.getElementById('code-lines'), {childList: true});")
        result = check_page_with(*page_with_script(self.page_path, "no-removed", wrong))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(result.stdout, "".join("%s: %s, not %d\n" % (item, "0 removed lines", len(lines))
                                                for item, lines in self.removed_of(self.data)))
        self.assertIn("c3.s6: 0 removed lines, not 3\n", result.stdout)

    def test_the_removed_lines_of_a_part_in_two_steps(self):
        # A commit that replaces one line of app.py with three lines, in two steps: the page shows the removed line
        # only in the step with the first added line, and check_page.py gets the same lines from the page data.
        with tempfile.TemporaryDirectory() as tmp:
            shas, folder, _ = fixture.make_page(os.path.realpath(tmp))
            repo = shas["repo"]
            app = os.path.join(repo, "app.py")
            write(app, read(app).replace("    return 2\n", "    a = 1\n    b = 1\n    return a + b\n", 1))
            fixture.run_git(repo, "commit", "--quiet", "-am", "Add two values in f2")
            review = review_file.load(folder)
            review_file.update(review, repo)
            review["sections"][-1].update(next=3, steps=[
                {"id": "c5.s1", "file": "app.py", "parts": ["p1:1-2"], "text": "Add a and b."},
                {"id": "c5.s2", "file": "app.py", "parts": ["p1:3-3"], "text": "Return their sum."}])
            review_file.save(folder, review)
            path = review_page.build(folder)[0]
            data = page_data(path)
            section = data["sections"][-1]
            self.assertEqual([check_page.expected(data, section, step)[1:] for step in section["steps"]],
                             [(["    a = 1", "    b = 1"], ["    return 2"]), (["    return a + b"], [])])
            page = self.open(path)
            for step in section["steps"]:
                self.show(page, step["id"])
                self.assertEqual(page.eval_on_selector_all(REMOVED + " .src", TEXTS), check_page.expected(data, section, step)[2])
            result = subprocess.run([sys.executable, CHECK_PAGE, path], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("18 steps match. ", result.stdout)

    def test_check_page_reports_a_websocket(self):
        # A page that opens a WebSocket to a port of this computer. The test has that port, and gives no answer.
        # The browser does not give a WebSocket to the function that stops the requests, and a WebSocket is not in
        # the requests of the page. Thus the check cannot stop it, but the check must tell it.
        server = socket.socket()
        self.addCleanup(server.close)
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        url = "ws://127.0.0.1:%d/x" % server.getsockname()[1]
        result = check_page_with(*page_with_script(self.page_path, "socket", "new WebSocket(%s);" % json.dumps(url)))
        self.assertEqual((result.returncode, result.stdout), (1, "network request: %s\n" % url), result.stderr)


class RenameTest(PageTest):
    """A commit that gives files a new path: the page of fixture.make_rename_page (cls.rename_path). Section c5 adds
    the files, c6 gives them a new path, and c7 changes `src/new name.py` again."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.rename_path = fixture.make_rename_page(os.path.realpath(tmp.name))[2]

    def head(self, page):
        """The path at the top of the code panel, and the notes after it."""
        return page.text_content(HEAD_PATH), page.eval_on_selector_all(HEAD_NOTES, TEXTS)

    def test_a_renamed_file_shows_its_old_path_and_only_its_changed_lines(self):
        page = self.open(self.rename_path)
        self.show(page, "c6.s4")
        self.assertEqual(self.head(page), ("src/new name.py", ["renamed from lib/old name.py"]))
        panel = page.evaluate(PANEL)
        self.assertEqual((len(panel["src"]), panel["hl"]), (87, 1))  # before: 87 highlighted lines, and a second file
        self.assertEqual(page.eval_on_selector_all("#code-lines .ln.hl .src", TEXTS), ["    return 70"])
        self.assertEqual(page.locator("#code-lines button.cut").count(), 1)
        self.assertEqual(page.eval_on_selector_all(REMOVED, TEXTS), ["    return 7"])
        self.assertIn(["t-keyword", "return"], page.evaluate(REMOVED_PIECES))  # the removed line has its colors

    def test_a_file_with_only_a_new_path_shows_its_notes_and_no_lines(self):
        page = self.open(self.rename_path)
        for item_id, head in (("c6.s2", ("moved.txt", ["renamed from same.txt", "no other changes"])),
                              ("c6.s3", ("pic2.bin", ["renamed from pic.bin", "no other changes"])),
                              ("c6.s5", ("start.sh", ["renamed from tool.sh", "mode 100644 → 100755"]))):
            with self.subTest(item_id):
                self.show(page, item_id)
                self.assertEqual(self.head(page), head)
                self.assertEqual(page.locator("#code-lines .ln, #code-lines button.cut").count(), 0)

    def test_the_old_path_shows_only_in_the_commit_of_the_new_path(self):
        page = self.open(self.rename_path)
        for item_id, head in (("c5.s3", ("lib/old name.py", [])), ("c6.s1", ("copy.txt", [])),
                              ("c7.s1", ("src/new name.py", []))):
            with self.subTest(item_id):
                self.show(page, item_id)
                self.assertEqual(self.head(page), head)
        # c7 starts from the file of c6: line 20 has the change of c6, and line 2 has the change of c7.
        panel = page.evaluate(PANEL)
        self.assertEqual((len(panel["src"]), panel["hl"], panel["src"][1], panel["src"][19]),
                         (87, 1, "    return 10", "    return 70"))

    def test_the_files_of_the_commit_show_the_old_paths(self):
        page = self.open(self.rename_path)
        self.show(page, "c6")
        self.assertEqual(page.eval_on_selector_all("#code-lines .list li", LIST_ROWS), [
            [["path", "copy.txt"], ["plus", "+30"], ["minus", "−0"]],
            [["path", "moved.txt"], ["what", "renamed from same.txt"], ["what", "no other changes"]],
            [["path", "pic2.bin"], ["what", "renamed from pic.bin"], ["what", "no other changes"]],
            [["path", "src/new name.py"], ["what", "renamed from lib/old name.py"], ["plus", "+1"], ["minus", "−1"]],
            [["path", "start.sh"], ["what", "renamed from tool.sh"], ["what", "mode 100644 → 100755"]],
            [["path", "thé.md"], ["what", "renamed from café.md"], ["plus", "+1"], ["minus", "−1"]]])
        self.show(page, "c1")  # a commit without a renamed file: the rows of today
        self.assertEqual(page.eval_on_selector_all("#code-lines .list li", LIST_ROWS),
                         [[["path", "app.py"], ["plus", "+4"], ["minus", "−1"]]])

    def test_a_long_old_path_goes_below_the_path(self):
        # `renamed from` with a long path is wider than the panel. Before, it took all the width of the row: the
        # path had no width (one character on each line), and the panel moved sideways.
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = fixture.make_long_path_page(os.path.realpath(tmp.name))
        (long_old, long_new), (moved_old, moved_new) = fixture.LONG_RENAMED, fixture.LONG_MOVED
        for size, least in ((WIDE, 300), (NARROW, 150)):
            with self.subTest(size=size):
                page = self.open(path, size=size)
                self.show(page, "c6")
                self.assertEqual(page.eval_on_selector_all("#code-lines .list li", LIST_ROWS), [
                    [["path", long_new], ["what", "renamed from " + long_old], ["plus", "+1"], ["minus", "−1"]],
                    [["path", "b.txt"], ["what", "renamed from a.txt"], ["plus", "+1"], ["minus", "−1"]],
                    [["path", moved_new], ["what", "renamed from " + moved_old], ["what", "no other changes"]]])
                long, short, moved = page.eval_on_selector_all("#code-lines .list li", LIST_BOXES)
                # A row with numbers and a row with a summary: the old path is below the path, at its left side,
                # and the other texts of the row stay on the first line
                for row in (long, moved):
                    (left, top, right, bottom), old, *rest = row
                    self.assertGreaterEqual(right - left, least, "the width of the path")
                    self.assertGreaterEqual(old[1], bottom, "the old path is below the path")
                    self.assertEqual(old[0], left, "the old path starts where the path starts")
                    self.assertEqual([box[1] for box in rest], [top] * len(rest), "the first line of the row")
                self.assertTrue(page.evaluate("() => { const c = document.getElementById('code-lines');"
                                              " return c.scrollWidth <= c.clientWidth; }"), "the panel moves sideways")
                # A row that has the space keeps one line: the path, then the old path at the numbers
                path_box, old, plus, minus = short
                self.assertEqual((old[1], plus[1], minus[1]), (path_box[1],) * 3)
                self.assertLess(path_box[2], old[0])
                self.assertTrue(0 <= plus[0] - old[2] <= 16, short)

    def test_check_page_on_a_page_with_renamed_files(self):
        # The browser and the Python rebuild give the same lines, also for c7, which starts from the renamed file.
        result = subprocess.run([sys.executable, CHECK_PAGE, self.rename_path], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r"^29 steps match\. No script errors\. No network requests\. \d+\.\d KB\.\n$")

    def test_check_page_on_a_page_with_the_history_of_a_path(self):
        # A file that gets a new path and then its first path again, and a file at the path of a removed file: the
        # removed lines of a step are from the text of the file before its commit, at the path that it had then.
        with tempfile.TemporaryDirectory() as tmp:
            path = fixture.make_path_history_page(os.path.realpath(tmp))[2]
            data = page_data(path)
            removed = {step["id"]: check_page.expected(data, section, step)[2]
                       for section in data["sections"][4:] for step in section["steps"]}
            self.assertEqual({item: lines for item, lines in removed.items() if lines and len(lines) < 9},
                             {"c6.s1": ["    return 1"], "c7.s1": ["    return 2"], "c8.s1": ["    return 3"],
                              "c9.s1": ["    return 4"], "c10.s1": ["    return 5"], "c12.s1": ["    return 1"],
                              "c13.s1": ["    return 2"]})
            self.assertEqual(len(removed["c11.s1"]), 60)  # gone.py: the commit removes the file
            result = subprocess.run([sys.executable, CHECK_PAGE, path], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertRegex(result.stdout, r"^27 steps match\. No script errors\. No network requests\. \d+\.\d KB\.\n$")


class ColorTest(PageTest):
    """The colors of the code: the fixture page, and the page of make_color_page (cls.color_path)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.color_path = make_color_page(os.path.realpath(tmp.name))

    def pieces(self, page, n):
        return page.evaluate(PIECES, n)

    def rebuilt(self, step_id):
        """The rows of a step of the fixture page as the panel must show them."""
        section = next(s for s in self.data["sections"] if any(step["id"] == step_id for step in s["steps"]))
        step = next(step for step in section["steps"] if step["id"] == step_id)
        return [shown(line) for line in review_page.rebuild(self.data, section["id"], step["file"], step["n"])]

    def test_python_has_colors(self):
        page = self.open()
        self.show(page, "c1.s1")
        self.assertIn(["t-keyword", "def"], page.evaluate(PIECES, 1))
        self.assertIn(["t-function", "f1"], page.evaluate(PIECES, 1))
        self.assertIn(["t-keyword", "return"], page.evaluate(PIECES, 2))
        self.assertIn(["t-number", "100"], page.evaluate(PIECES, 2))
        self.assertIn(["t-comment", "# end"], page.evaluate(PIECES, page.locator("#code-lines .ln").count()))
        self.assertEqual(page.evaluate(COLOR, "#code-lines .t-keyword"), "rgb(207, 34, 46)")

    def test_dark_mode_colors(self):
        page = self.open(color_scheme="dark")
        self.show(page, "c1.s1")
        self.assertEqual(page.evaluate(COLOR, "#code-lines .t-keyword"), "rgb(255, 123, 114)")

    def test_a_text_file_has_no_colors(self):
        page = self.open()
        self.show(page, "c3.s5")
        self.assertEqual(page.evaluate(PANEL)["src"], ["one", "TWO two\x0c\tthree"])
        self.assertEqual(page.locator(SPANS).count(), 0)

    def test_markdown_and_html_have_colors(self):
        page = self.open()
        self.show(page, "c3.s2")
        title = page.evaluate("() => [...document.querySelectorAll('#code-lines .ln')[0].querySelectorAll('.src .t-title')]"
                              ".filter(s => !s.parentElement.closest('.t-title')).map(s => s.textContent).join('')")
        self.assertEqual(title, "# Read me")
        self.show(page, "c2.s3")
        self.assertGreater(page.locator("#code-lines .src .t-tag").count(), 0)

    def test_html_code_makes_only_spans(self):
        # The code of page.html has <script>alert("x")</script></script><!--: it gets the colors of HTML, and stays text.
        dialogs = []
        page = self.open(on={"dialog": lambda d: (dialogs.append(d.message), d.dismiss())})
        self.show(page, "c2.s3")
        self.assertGreater(page.locator(SPANS).count(), 0)
        other = page.eval_on_selector_all("#code-lines .src *", "els => els.filter(e => e.tagName !== 'SPAN'"
                                          " || [...e.attributes].some(a => a.name !== 'class')).map(e => e.outerHTML)")
        self.assertEqual(other, [])
        self.assertEqual(page.evaluate(PANEL)["src"].count('<script>alert("x")</script></script><!--'), 1)
        self.assertEqual(dialogs, [])

    def test_a_multi_line_string_has_its_color_on_each_line(self):
        page = self.open(self.color_path)
        self.show(page, "c5.s4")
        has_string = "n => [...document.querySelectorAll('#code-lines .ln')[n - 1].querySelectorAll('.src span')]" \
                     ".some(s => s.classList.contains('t-string'))"
        self.assertEqual([page.evaluate(has_string, n) for n in range(1, 6)], [False, True, True, True, False])

    def test_crlf_rows_keep_their_text(self):
        page = self.open(self.color_path)
        self.show(page, "c5.s3")
        self.assertEqual(page.evaluate(PANEL)["src"], ["x = 1", 'y = "a"'])
        self.assertIn(["t-number", "1"], self.pieces(page, 1))
        self.assertIn(["t-string", '"a"'], self.pieces(page, 2))

    def test_names_and_shebangs(self):
        page = self.open(self.color_path)
        self.show(page, "c5.s1")  # Gemfile: Ruby by its name
        self.assertIn(["t-string", '"rails"'], self.pieces(page, 1))
        self.show(page, "c5.s5")  # hook: #!/bin/sh
        self.assertIn(["t-builtin t-class-name", "echo"], self.pieces(page, 2))
        self.assertEqual(page.evaluate(COLOR, "#code-lines .t-shebang"), "rgb(89, 99, 110)")
        self.show(page, "c5.s7")  # tool: #!/usr/bin/env python3
        self.assertIn(["t-keyword", "print"], self.pieces(page, 2))
        self.show(page, "c5.s6")  # odd.constructor: a name of a property of each JS object, not a language
        self.assertEqual(page.evaluate(PANEL)["src"], ["x = 1"])
        self.assertEqual(page.locator(SPANS).count(), 0)

    def test_a_file_above_the_limit_gets_its_colors_after_the_lines(self):
        self.assertGreater(len(big_js()) - 1, color_limit())  # the rows joined with "\n", without the last "\n"
        page = self.open(self.color_path, before=HOLD_FRAMES)
        self.show(page, "c5.s2")  # big.js
        self.assertEqual(page.locator("#code-lines .ln").count(), big_js().count("\n"))
        self.assertEqual(page.evaluate(PANEL)["src"][0], "var a = 1;")
        self.assertEqual(page.locator(SPANS).count(), 0, "the lines show before the colors")
        page.evaluate(RUN_FRAMES)
        page.wait_for_function(ALL_COLORED, timeout=SLOW)
        self.assertIn(["t-keyword", "var"], self.pieces(page, 1))
        self.assertIn(["t-number", "1"], self.pieces(page, big_js().count("\n")))
        self.assertEqual(page.evaluate(PANEL)["src"], big_js().splitlines(), "the colors do not change the text")

    def test_a_file_above_the_second_limit_has_no_colors(self):
        self.assertIn("const LATER_LIMIT = %d;" % LATER_LIMIT, read(review_page.TEMPLATE))
        self.assertGreater(len(huge_js()) - 1, LATER_LIMIT)
        page = self.open(self.color_path, before=HOLD_FRAMES)
        self.show(page, "c5.s11")  # zz-huge.js
        self.assertEqual(page.locator("#code-lines .ln").count(), huge_js().count("\n"))
        self.assertEqual(page.evaluate("held.length"), 0, "no work for the colors of this file")
        self.assertEqual(page.locator(SPANS).count(), 0)

    def test_a_new_view_stops_the_colors_of_the_view_before_it(self):
        page = self.open(self.color_path, before=HOLD_FRAMES)
        page.evaluate(COUNT_TOKENIZE)
        self.show(page, "c5.s2")  # big.js: the work for its colors waits for a frame
        self.show(page, "c5.s4")  # doc.py: colors at once
        self.assertEqual(page.evaluate("tokenized"), 1, "only doc.py")
        pieces = self.pieces(page, 1)
        self.assertIn(["t-keyword", "def"], pieces)
        page.evaluate(RUN_FRAMES)
        page.wait_for_timeout(100)
        self.assertEqual(page.evaluate("tokenized"), 1, "no work for big.js, which the panel does not show")
        self.assertEqual(self.pieces(page, 1), pieces)

    def test_an_error_of_prism_in_a_large_file_gives_plain_rows(self):
        page = self.open(self.color_path)  # open() fails the test on a script error
        page.evaluate("() => { window.tokenized = 0; Prism.tokenize = () => { tokenized += 1; throw new Error('test'); }; }")
        self.show(page, "c5.s2")
        page.wait_for_function("tokenized > 0", timeout=SLOW)
        page.wait_for_timeout(50)
        self.assertEqual(page.evaluate(PANEL)["src"][0], "var a = 1;")
        self.assertEqual(page.locator(SPANS).count(), 0)

    def test_the_removed_lines_of_a_large_file_get_colors(self):
        page = self.open(self.color_path)
        self.show(page, "c6.s1")  # big.js: the first line changes
        page.wait_for_function(ALL_COLORED, timeout=SLOW)
        self.assertIn(["t-number", "2"], self.pieces(page, 1))
        page.wait_for_function("document.querySelector('#code-lines .removed .src span')", timeout=SLOW)
        self.assertIn(["t-keyword", "var"], page.evaluate(REMOVED_PIECES))
        self.assertIn(["t-number", "1"], page.evaluate(REMOVED_PIECES))
        self.assertEqual(page.eval_on_selector_all("#code-lines .removed", TEXTS), ["var a = 1;"])
        cut = page.locator("#code-lines button.cut")
        cut.click()
        cut.click()  # the removed lines that a click on the mark shows get their colors too
        page.wait_for_function("document.querySelector('#code-lines .removed .src span')", timeout=SLOW)
        self.assertIn(["t-keyword", "var"], page.evaluate(REMOVED_PIECES))

    def test_a_file_with_a_long_line_has_no_colors(self):
        # Prism needs a time that grows with the square of the length of one line (for example in Markdown).
        page = self.open(self.color_path)
        self.show(page, "c5.s9")  # wide.md
        self.assertEqual(page.evaluate(PANEL)["src"], wide_md().splitlines())
        self.assertEqual(page.locator(SPANS).count(), 0)

    def test_decorators_and_annotations_have_the_type_color(self):
        # Prism gives them the classes of the type group and the class t-punctuation: the type color wins.
        page = self.open(self.color_path)
        self.show(page, "c5.s8")  # view.py: @property
        self.assertEqual(page.evaluate(COLOR, "#code-lines .t-decorator"), "rgb(149, 56, 0)")
        self.show(page, "c5.s10")  # widget.java: @Override
        self.assertEqual(page.evaluate(COLOR, "#code-lines .t-annotation"), "rgb(149, 56, 0)")

    def test_removed_lines_have_colors(self):
        page = self.open()
        self.show(page, "c1.s1")
        cut = page.locator("#code-lines button.cut")
        for _ in range(2):  # the second time, after a click that hides them and a click that shows them again
            self.assertIn(["t-keyword", "return"], page.evaluate(REMOVED_PIECES))
            self.assertIn(["t-number", "1"], page.evaluate(REMOVED_PIECES))
            self.assertEqual(page.eval_on_selector_all("#code-lines .removed", TEXTS), ["    return 1"])
            cut.click()
            self.assertEqual(page.locator("#code-lines .removed").count(), 0)
            cut.click()

    def test_the_page_has_each_language(self):
        page = self.open()
        names = page.evaluate("Object.keys(Prism.languages)")
        self.assertEqual([name for name in PRISM_NAMES if name not in names], [])

    def test_a_page_without_prism(self):
        html = re.sub(r'(<script id="prism" data-manual>).*?(</script>)', r"\1\2", read(self.page_path), count=1, flags=re.S)
        self.assertNotIn("Lea Verou", html)
        path = os.path.join(os.path.dirname(self.page_path), "no-prism.html")
        with open(path, "w", encoding="utf-8") as f:
            f.write(html)
        page = self.open(path)
        self.show(page, "c1.s1")
        self.assertEqual(page.evaluate(PANEL)["src"], self.rebuilt("c1.s1"))
        self.assertEqual(page.locator(SPANS).count(), 0)

    def test_an_error_of_prism_gives_plain_rows(self):
        page = self.open()  # open() fails the test on a script error
        page.evaluate("() => { Prism.tokenize = () => { throw new Error('test'); }; }")
        self.show(page, "c1.s2")
        self.assertEqual(page.evaluate(PANEL)["src"], self.rebuilt("c1.s2"))
        self.assertEqual(page.locator(SPANS).count(), 0)


class MoreColorTest(PageTest):
    """The colors of YAML, of the YAML at the start of a Markdown file, of JSX, and of PHP in HTML: the page of
    make_more_color_page (cls.more_path)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.more_path = make_more_color_page(os.path.realpath(tmp.name))

    def words(self, page, n, name):
        """The texts of the pieces of row n (from 1) that have the class `name`."""
        return [text for names, text in page.evaluate(PIECES, n) if name in names.split()]

    def test_the_yaml_at_the_start_of_a_markdown_file_has_colors(self):
        # Prism makes the rule for this part of Markdown from its YAML rules, when the Markdown part loads. Thus, the
        # YAML part of assets/prism.js must be before the Markdown part.
        page = self.open(self.more_path)
        self.show(page, "c5.s3")
        self.assertEqual([self.words(page, 2, "t-key"), self.words(page, 3, "t-key")], [["title"], ["draft"]])
        self.assertEqual(self.words(page, 3, "t-boolean"), ["true"])
        self.assertEqual("".join(text for names, text in page.evaluate(PIECES, 6) if names == "t-title t-important"), "# Title")
        self.assertEqual([shown(line) for line in MORE_COLOR_FILES["front.md"].decode().split("\n")[:-1]],
                         page.locator("#code-lines .ln .src").all_text_contents())

    def test_a_yaml_key_and_null_do_not_have_the_color_of_a_keyword(self):
        # A key had the red of a keyword for each line of a YAML file. A key has the color of a tag, as a property of
        # CSS and of JSON. `null` has the color of a constant, as `true` and a number.
        for scheme, tag, constant in (("light", "rgb(17, 99, 41)", "rgb(5, 80, 174)"), ("dark", "rgb(126, 231, 135)", "rgb(121, 192, 255)")):
            with self.subTest(scheme):
                page = self.open(self.more_path, color_scheme=scheme)
                self.show(page, "c5.s1")
                self.assertEqual(self.words(page, 1, "t-key"), ["name"])
                colors = [page.evaluate(COLOR, "#code-lines " + selector) for selector in (".t-key", ".t-null", ".t-boolean", ".t-number")]
                self.assertEqual(colors, [tag, constant, constant, constant])
                self.show(page, "c5.s2")
                self.assertEqual((self.words(page, 1, "t-null"), page.evaluate(COLOR, "#code-lines .t-null")), (["null"], constant))

    def test_the_text_in_a_jsx_element_has_no_colors(self):
        # Without the two hooks of Prism for the pieces, the words of the text had the colors of JavaScript.
        page = self.open(self.more_path)
        self.show(page, "c5.s6")
        self.assertEqual(self.words(page, 2, "t-keyword"), ["return"])
        self.assertEqual(self.words(page, 2, "t-plain-text"), ["if this is text, return the new class"])
        self.assertEqual(self.words(page, 2, "t-attr-name"), ["className"])
        self.assertEqual(page.evaluate(COLOR, "#code-lines .t-plain-text"), page.evaluate(COLOR, "#code-lines"))
        # A .tsx file. Its first line has a type between "<" and ">" in a "generic-function" piece of Prism.
        self.show(page, "c5.s13")  # with-generic.tsx
        self.assertEqual((self.words(page, 3, "t-keyword"), self.words(page, 3, "t-plain-text")), (["return"], ["if this is text for you"]))
        self.assertEqual(self.words(page, 1, "t-function"), ["useState"])

    def test_a_php_file_with_html_has_the_colors_of_the_two_languages(self):
        page = self.open(self.more_path)
        self.show(page, "c5.s4")
        self.assertEqual(self.words(page, 1, "t-keyword"), [], "the words of the text of an element are not PHP")
        self.assertEqual(self.words(page, 1, "t-attr-name"), ["class"])
        self.assertEqual((self.words(page, 2, "t-keyword"), self.words(page, 2, "t-variable")), (["if"], ["$a"]))
        self.assertEqual(self.words(page, 4, "t-keyword"), ["endif"])
        # The <br> has no closing tag. The rules for the tags of a .jsx file are not for the HTML of a PHP file.
        self.assertEqual("".join(self.words(page, 5, "t-punctuation")), "<>")
        self.assertEqual(page.locator("#code-lines .ln .src").all_text_contents(),
                         MORE_COLOR_FILES["page.phtml"].decode().split("\n")[:-1])

    def test_pieces_with_a_different_text_give_the_pieces_with_no_hooks(self):
        # The first hook of the PHP part changes the text that Prism divides, and the second hook puts the PHP back.
        # If a hook gives pieces whose text is not the text of the file, the panel must not show that text: the
        # file gets the pieces of Prism.tokenize with no hooks, as before the page did the hooks. The same is true
        # for pieces that have only the first line of the file.
        for change, text in (("other text", "env.code.toUpperCase()"), ("less text", "env.code.split('\\n')[0]")):
            page = self.open(self.more_path)
            # The hook of the test puts its text in the position of all the pieces.
            page.evaluate("() => Prism.hooks.add('after-tokenize', env => { env.tokens.splice(0, env.tokens.length, %s); })" % text)
            for step, name, row, keywords in (("c5.s4", "page.phtml", 2, ["if"]), ("c5.s6", "view.jsx", 2, ["return", "if", "this", "return", "new"]),
                                              ("c5.s1", "conf.yml", 2, [])):
                with self.subTest(change=change, name=name):
                    self.show(page, step)
                    self.assertEqual(page.locator("#code-lines .ln .src").all_text_contents(),
                                     MORE_COLOR_FILES[name].decode().split("\n")[:-1])
                    self.assertEqual(self.words(page, row, "t-keyword"), keywords)
                    self.assertGreater(len(page.evaluate(PIECES, row)), 0)

    def test_pieces_of_prism_with_a_different_text_give_plain_rows(self):
        # Prism.tokenize gives pieces whose text is not the text of the file: the rows have the text of the file,
        # with no colors.
        page = self.open(self.more_path)
        page.evaluate("() => { Prism.tokenize = code => [code.toUpperCase()]; }")
        for step, name in (("c5.s4", "page.phtml"), ("c5.s6", "view.jsx"), ("c5.s1", "conf.yml")):
            with self.subTest(name):
                self.show(page, step)
                self.assertEqual(page.locator("#code-lines .ln .src").all_text_contents(),
                                 MORE_COLOR_FILES[name].decode().split("\n")[:-1])
                self.assertEqual(page.locator("#code-lines .ln .src span").count(), 0)

    def test_the_code_after_an_element_keeps_its_colors(self):
        # The JSX part of Prism finds the end of an element only when the closing tag is a piece. In these files, a
        # different piece has a closing tag, or a type in "<" and ">" is a tag with no end. Then the part gives
        # plain text to the code after the element that is not between "{" and "}". Such a file gets the pieces
        # with no hooks. The last line of three of the files is "}", and the last line of one file is a statement.
        # In with-no-end.jsx, the element has no closing tag: its "plain-text" piece has no "<", ">", "{" or "}", and
        # only the tag that is open at the end of the file shows the error.
        page = self.open(self.more_path)
        for step, name, row, keywords in (("c5.s7", "view.tsx", 4, ["export", "function"]),
                                          ("c5.s18", "with-quotes.jsx", 4, ["export", "function"]),
                                          ("c5.s24", "with-type.tsx", 2, ["export", "const"]),
                                          ("c5.s16", "with-no-end.jsx", 2, ["export", "function"])):
            with self.subTest(name):
                self.show(page, step)
                self.assertEqual(self.words(page, row, "t-keyword"), keywords)
                self.assertEqual(page.locator("#code-lines .ln .src").all_text_contents(),
                                 MORE_COLOR_FILES[name].decode().split("\n")[:-1])

    def test_the_code_in_a_plain_text_piece_keeps_its_colors(self):
        # The JSX part of Prism makes one "plain-text" piece from all the pieces in an element that are not a tag and
        # not between "{" and "}". That is correct only when each tag of the file is a piece, and the tag pattern of
        # Prism does not know each tag. A "plain-text" piece with "<", ">", "{" or "}" has code: JSX does not permit
        # these characters in the text of an element. Such a file gets the pieces with no hooks.
        # - with-tag.tsx: in a .tsx file, an opening tag directly after a tag is not a tag. Its attributes were text.
        # - with-braces.jsx: a tag that has an attribute with four levels of "{" is not a tag.
        # - with-two.tsx: "item</button>" after "new" is the name of a class, and the second opening tag is not a
        #   tag. Its closing tag was the end of the first element: the line between them was text.
        # - with-attribute.tsx: the same name of a class, in the "{" and "}" of an attribute. The "plain-text" piece
        #   is not at the top level of the pieces.
        # - with-style.jsx: for Prism, all the text in a <style> element is one piece, also its "{" and "}".
        # - with-nested.tsx: the closing tag of an opening tag that is not a tag was the end of the <div> around it.
        #   Then the code after it, up to "}", was text of the <section>.
        page = self.open(self.more_path)
        for step, name, row, kind, words in (("c5.s21", "with-tag.tsx", 4, "t-string", ['"/home"', '"link"']),
                                             ("c5.s9", "with-braces.jsx", 4, "t-string", ['"submit"', '"primary"']),
                                             ("c5.s23", "with-two.tsx", 5, "t-keyword", ["export", "function"]),
                                             ("c5.s8", "with-attribute.tsx", 6, "t-keyword", ["return"]),
                                             ("c5.s20", "with-style.jsx", 4, "t-property", ["color"]),
                                             ("c5.s15", "with-nested.tsx", 4, "t-keyword", ["if", "null"])):
            with self.subTest(name):
                self.show(page, step)
                self.assertEqual(self.words(page, row, kind), words)
                self.assertEqual(page.locator("#code-lines .src .t-plain-text").count(), 0)
                self.assertEqual(page.locator("#code-lines .ln .src").all_text_contents(),
                                 MORE_COLOR_FILES[name].decode().split("\n")[:-1])

    def test_a_closing_tag_in_a_type_piece_stops_the_hooks(self):
        # In a .tsx file, "count < 3" and the text up to a subsequent "=> (" are one "generic-function" piece for
        # Prism (a type between "<" and ">"), with the closing tag of the element in it. The element has no end for
        # the JSX part, and the part can make plain text from code that has no "<", ">", "{" or "}".
        # - with-compare.tsx: code that looks usual. A second such piece has the "}" of the function in it.
        # - with-cancel.tsx: two opening tags in the object are not tags for Prism (four levels of "{"). Their
        #   closing tags are the end of <li> and <ul> for the part: at the end of the file no element is open.
        # - with-same.tsx: all the elements are <div>. The closing tag of the <div> around is the end of the first
        #   <div> for the part, and the closing tag in the object is the end of the <div> around: the tag pieces
        #   are balanced. Only the closing tag in the "generic-function" piece shows the error.
        page = self.open(self.more_path)
        for step, name, row in (("c5.s11", "with-compare.tsx", 10), ("c5.s10", "with-cancel.tsx", 9), ("c5.s19", "with-same.tsx", 9)):
            with self.subTest(name):
                self.show(page, step)
                self.assertEqual((self.words(page, row, "t-keyword"), self.words(page, row, "t-string")), (["const"], ['"a"']))
                self.assertEqual(page.locator("#code-lines .src .t-plain-text").count(), 0)
                self.assertEqual(page.locator("#code-lines .ln .src").all_text_contents(),
                                 MORE_COLOR_FILES[name].decode().split("\n")[:-1])

    def test_tags_that_are_not_balanced_stop_the_hooks(self):
        # The JSX part of Prism knows the open elements only from the tag pieces. with-tags.jsx has nine tag pieces:
        # <> 1, <a> 2, <b> 3, <a> 4, </a> 5, </b> 6, <br /> 7, </a> 8, </> 9. A hook of the test makes text from some of
        # them. Then the tag pieces are not balanced, and the file gets the pieces with no hooks: the words of its
        # text are keywords.
        # - 4: </a> 5 does not close the last open tag <b>. (The part ignores it, and has no open element at the end.)
        # - 4 and 8: the same, and the number of the tags that open and that close is equal.
        # - 9: <> 1 is open at the end.
        # - 1: </> 9 closes no open tag.
        # With no change, the file keeps the pieces of the hooks: a tag with no name is a tag, and <br /> opens no
        # element.
        before = ["const", "if", "this", "new"]  # the keywords with no hooks
        for numbers, keywords in (([4], before), ([4, 8], before), ([9], before), ([1], before), ([], ["const"])):
            with self.subTest(numbers):
                page = self.open(self.more_path)
                page.evaluate(TAGS_TO_TEXT_HOOK, numbers)
                self.show(page, "c5.s22")  # with-tags.jsx
                self.assertEqual(self.words(page, 1, "t-keyword"), keywords)
                self.assertEqual(page.locator("#code-lines .ln .src").all_text_contents(),
                                 MORE_COLOR_FILES["with-tags.jsx"].decode().split("\n")[:-1])

    def test_a_plain_text_piece_with_a_sign_of_jsx_stops_the_hooks(self):
        # A hook of the test makes a "plain-text" piece from one piece of view.jsx that is only one character. With
        # "<" or ">" (they are pieces in the opening tag: the tag stays a tag), "{" or "}", the file gets the pieces
        # with no hooks: the words of its text are keywords, as before. With ";", the file keeps the pieces of the
        # hooks.
        before = ["return", "if", "this", "return", "new"]  # the keywords of row 2 with no hooks
        for sign, keywords, pieces in (("<", before, 0), (">", before, 0), ("{", before, 0), ("}", before, 0), (";", ["return"], 2)):
            with self.subTest(sign):
                page = self.open(self.more_path)
                page.evaluate(PLAIN_TEXT_HOOK, sign)
                self.show(page, "c5.s6")  # view.jsx
                self.assertEqual(self.words(page, 2, "t-keyword"), keywords)
                self.assertEqual(page.locator("#code-lines .src .t-plain-text").count(), pieces)

    def test_a_php_file_with_a_heredoc_keeps_its_colors(self):
        # The PHP part of Prism finds the PHP of a file with a pattern that does not know a heredoc. An apostrophe
        # in the heredoc gave no colors to the file, and "?>" in the heredoc was the end of the PHP. A quote with no
        # end also gave no colors to the file (with-error.php, where the PHP starts with "<?" only). These files get
        # the pieces with no hooks.
        page = self.open(self.more_path)
        for step, name, row, variable in (("c5.s14", "with-heredoc.php", 5, "$text"), ("c5.s25", "with-xml.php", 5, "$xml"),
                                          ("c5.s12", "with-error.php", 3, "$a")):
            with self.subTest(name):
                self.show(page, step)
                self.assertEqual((self.words(page, row, "t-keyword"), self.words(page, row, "t-number")), (["function", "return"], ["1"]))
                self.assertEqual(self.words(page, 2, "t-variable"), [variable])
                self.assertEqual(page.locator("#code-lines .ln .src").all_text_contents(),
                                 MORE_COLOR_FILES[name].decode().split("\n")[:-1])

    def test_a_file_above_the_limit_gets_the_pieces_with_no_hooks(self):
        # For some texts, the hooks need a time that grows with the square of the length of the text. Thus, a file
        # that gets its colors after its lines gets the pieces with no hooks: the HTML has the colors of PHP, as before.
        page = self.open(self.more_path)
        self.show(page, "c5.s26")  # zz-large.phtml
        page.wait_for_function(ALL_COLORED, timeout=SLOW)
        self.assertEqual(self.words(page, 1, "t-keyword"), ["class", "if", "and", "else"])
        self.assertEqual(page.locator("#code-lines .src .t-tag").count(), 0)

    def test_the_rules_for_a_php_file_are_only_for_a_php_file(self):
        # "<<<" and "<?=" in a file that is not a PHP file do not stop the hooks: the text of the element is plain.
        page = self.open(self.more_path)
        self.show(page, "c5.s17")  # with-php.jsx
        self.assertEqual((self.words(page, 2, "t-keyword"), self.words(page, 2, "t-plain-text")), (["return"], ["if this is new text"]))

    def test_the_php_of_a_file_has_no_piece_around_it(self):
        # The PHP part puts one piece around the PHP of a file. That piece has no color. With a span for it, each
        # text of a PHP file was in a span, and the punctuation was not at the top level.
        page = self.open(self.more_path)
        self.show(page, "c5.s5")  # plain.php
        self.assertEqual(page.locator("#code-lines .src .t-php, #code-lines .src .t-language-php").count(), 0)
        self.assertEqual(page.evaluate(PIECES, 3), [["t-keyword", "public"], ["t-keyword", "function"],
                                                    ["t-function-definition t-function", "f"], ["t-keyword", "return"], ["t-number", "1"]])
        self.show(page, "c5.s4")  # page.phtml
        self.assertEqual(page.locator("#code-lines .src .t-php, #code-lines .src .t-language-php").count(), 0)
        self.assertEqual(page.evaluate(PIECES, 2), [["t-delimiter t-important", "<?php"], ["t-keyword", "if"], ["t-variable", "$a"],
                                                    ["t-delimiter t-important", "?>"]])

    def test_a_php_file_with_no_html_keeps_its_colors(self):
        page = self.open(self.more_path)
        self.show(page, "c5.s5")
        self.assertEqual(self.words(page, 2, "t-keyword"), ["class"])
        self.assertEqual(self.words(page, 2, "t-class-name"), ["A"])
        self.assertEqual((self.words(page, 3, "t-keyword"), self.words(page, 3, "t-number")), (["public", "function", "return"], ["1"]))
        self.assertEqual(page.evaluate(COLOR, "#code-lines .t-keyword"), "rgb(207, 34, 46)")

    def test_check_page_on_the_page_with_these_files(self):
        result = subprocess.run([sys.executable, CHECK_PAGE, self.more_path], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r"^42 steps match\. No script errors\. No network requests\.")


class MarkTest(PageTest):
    """The marks, the notes, the counts, the keys, and Send."""

    def test_approve_and_disapprove(self):
        page = self.open()
        self.assertEqual(self.counts(page), (0, 0, 21))
        self.on(page, APPROVE, "c1.s1")
        self.assertEqual(self.mark(page, "c1.s1"), {"mark": "ok", "approve": "true", "disapprove": "false", "note": None})
        self.assertEqual(self.counts(page), (1, 0, 20))
        self.assertEqual(self.current(page), "c1.s2", "Approve goes to the next item")
        self.on(page, DISAPPROVE, "c1.s2")
        self.assertEqual(self.mark(page, "c1.s2"), {"mark": None, "approve": "false", "disapprove": "true", "note": ""})
        self.assertEqual(page.evaluate(NOTE_FOCUS), "c1.s2")
        self.assertEqual(self.current(page), "c1.s2", "Disapprove keeps the item")
        self.assertEqual(self.counts(page), (1, 0, 20), "a Disapprove counts only when its note has text")
        page.keyboard.type("Too big.")
        self.assertEqual(self.mark(page, "c1.s2"), {"mark": "no", "approve": "false", "disapprove": "true", "note": "Too big."})
        self.assertEqual(self.counts(page), (1, 1, 19))
        self.on(page, APPROVE, "c1.s1")
        self.assertEqual(self.mark(page, "c1.s1"), {"mark": None, "approve": "false", "disapprove": "false", "note": None})
        self.assertEqual(self.counts(page), (0, 1, 20))

    def test_approve_goes_to_the_next_item(self):
        page = self.open()
        page.click(APPROVE % "branch")
        self.assertEqual(self.current(page), "c1.s1")
        page.keyboard.press("a")
        page.click(APPROVE % "c1.s2")
        self.assertEqual(self.current(page), "c1", "after the last step, its commit item")
        page.click(APPROVE % "c1")
        self.assertEqual((self.current(page), page.input_value("#jump")), ("c2.s1", "c2.s1"))
        self.assertEqual(self.counts(page), (4, 0, 17))
        # The next item in list order, also when it is approved already.
        page = self.open(before=stored(1, {"c1.s2": {"mark": "ok", "hash": self.item_hash("c1.s2")}}))
        self.on(page, APPROVE, "c1.s1")
        self.assertEqual(self.current(page), "c1.s2")

    def test_a_click_that_removes_a_mark_stays(self):
        page = self.open()
        self.on(page, APPROVE, "c1.s1")
        self.on(page, APPROVE, "c1.s1")
        self.assertEqual((self.current(page), self.mark(page, "c1.s1")["mark"]), ("c1.s1", None))
        page.click(DISAPPROVE % "c1.s1")
        page.click(DISAPPROVE % "c1.s1")
        self.assertEqual((self.current(page), self.mark(page, "c1.s1")["disapprove"]), ("c1.s1", "false"))

    def test_next_and_back(self):
        page = self.open()
        self.assertFalse(page.is_visible(ITEM % "branch" + " button.back"))
        page.click(ITEM % "branch" + " button.next")
        self.assertEqual(self.current(page), "c1.s1")
        page.click(ITEM % "c1.s1" + " button.back")
        self.assertEqual(self.current(page), "branch")
        self.assertEqual(self.counts(page), (0, 0, 21), "Next and Back give no mark")
        self.show(page, "c4")
        self.assertFalse(page.is_visible(ITEM % "c4" + " button.next"))
        self.assertTrue(page.is_visible(ITEM % "c4" + " button.back"))
        self.assertEqual(page.text_content(ITEM % "c4" + " .end"), "This is the last item. When you are ready, select Send.")
        self.assertEqual(page.locator("article .end").count(), 1)
        page.click(APPROVE % "c4")
        self.assertEqual((self.current(page), self.mark(page, "c4")["mark"]), ("c4", "ok"), "Approve on the last item stays")

    def test_a_note_stays_after_next_and_back(self):
        page = self.open()
        self.on(page, DISAPPROVE, "c1.s1")
        page.keyboard.type("Too big.")
        page.click(ITEM % "c1.s1" + " button.next")
        page.click(ITEM % "c1.s2" + " button.back")
        self.assertEqual(self.mark(page, "c1.s1"), {"mark": "no", "approve": "false", "disapprove": "true", "note": "Too big."})

    def test_a_held_key_gives_one_mark(self):
        # The browser repeats a held key. After a, the page shows an item that the reader did not see yet.
        page = self.open()
        page.keyboard.down("a")
        page.keyboard.down("a")  # a repeat of the key
        page.keyboard.up("a")
        self.assertEqual((self.current(page), self.counts(page)), ("c1.s1", (1, 0, 20)))

    def test_a_double_click_on_approve_gives_one_mark(self):
        # The second click lands on the Approve button of the next item, which the reader did not see yet.
        page = self.open()
        self.show(page, "c3.s4")
        page.dblclick(APPROVE % "c3.s4")
        self.assertEqual((self.current(page), self.counts(page)), ("c3.s5", (1, 0, 20)))

    def test_the_focus_goes_into_the_new_item(self):
        page = self.open()
        page.focus(ITEM % "branch" + " button.next")
        page.keyboard.press("Enter")
        self.assertEqual(self.current(page), "c1.s1")
        self.assertTrue(page.evaluate("document.activeElement.matches('%s')" % (ITEM % "c1.s1" + " button.next")),
                        "after Next, the focus is on Next of the new item")
        page.keyboard.press("Enter")
        self.assertEqual(self.current(page), "c1.s2")
        page.focus(APPROVE % "c1.s2")
        page.keyboard.press("Enter")
        self.assertEqual(self.current(page), "c1")
        self.assertEqual(page.evaluate("document.activeElement.dataset.id"), "c1", "after Approve, the focus is on the new item")
        page.keyboard.press("Enter")
        self.assertEqual((self.current(page), self.counts(page)), ("c1", (1, 0, 20)), "Enter on the item gives no mark")
        page.focus("#jump")
        self.show(page, "c3.s4")
        self.assertEqual(page.evaluate("document.activeElement.id"), "jump", "a move from the dropdown keeps the focus there")

    def test_one_mark_replaces_the_other(self):
        page = self.open()
        self.on(page, DISAPPROVE, "c1.s2")
        page.keyboard.type("Too big.")
        self.on(page, APPROVE, "c1.s2")
        self.assertEqual(self.mark(page, "c1.s2"), {"mark": "ok", "approve": "true", "disapprove": "false", "note": None})
        self.assertEqual(self.counts(page), (1, 0, 20))
        self.assertEqual(self.send(page), self.answers("ok c1.s2"), "the note of the old mark is not sent")
        self.close_answers(page)
        self.on(page, DISAPPROVE, "c1.s2")
        self.assertEqual(self.mark(page, "c1.s2"), {"mark": "no", "approve": "false", "disapprove": "true", "note": "Too big."},
                         "the note stays in its box")
        self.on(page, DISAPPROVE, "c1.s2")
        self.assertEqual(self.mark(page, "c1.s2"), {"mark": None, "approve": "false", "disapprove": "false", "note": None})
        self.assertEqual(self.counts(page), (0, 0, 21))

    def test_a_disapprove_counts_only_with_a_note(self):
        # Until its note has text, a Disapprove is not a mark: it does not count, and Send leaves it out.
        page = self.open()
        self.on(page, DISAPPROVE, "c1.s2")
        page.keyboard.type(" ")
        page.keyboard.press("Enter")
        self.assertEqual(self.mark(page, "c1.s2"), {"mark": None, "approve": "false", "disapprove": "true", "note": " \n"})
        self.assertEqual(self.counts(page), (0, 0, 21))
        self.assertTrue(page.is_disabled("#send"))
        self.on(page, APPROVE, "c1.s1")
        self.assertEqual(self.send(page), self.answers("ok c1.s1"))

    def test_the_submit_buttons_show_with_the_note(self):
        # The two buttons show only with the note of a Disapprove. They are grey until the note has text.
        page = self.open(before=stored(1, {"c2.s1": {"mark": "no", "note": "Why?", "hash": self.item_hash("c2.s1")},
                                           "c2.s2": {"mark": "no", "note": " \n", "hash": self.item_hash("c2.s2")}}))
        self.assertEqual(page.evaluate(SUBMITS, "c2.s1"), {"row": True, "submit": True, "finish": True}, "a kept note")
        self.assertEqual(page.evaluate(SUBMITS, "c2.s2"), {"row": True, "submit": False, "finish": False},
                         "a kept note of white space")
        self.show(page, "c1.s1")
        self.assertFalse(page.evaluate(SUBMITS, "c1.s1")["row"], "no mark")
        page.click(DISAPPROVE % "c1.s1")
        self.assertEqual(page.eval_on_selector_all(ITEM % "c1.s1" + " > .note + .submits > button", "bs => bs.map(b => b.textContent)"),
                         ["Submit", "Submit and end walkthrough"], "the row is directly below the note")
        self.assertEqual(page.evaluate(SUBMITS, "c1.s1"), {"row": True, "submit": False, "finish": False}, "an empty note")
        page.keyboard.type(" ")
        page.keyboard.press("Enter")
        self.assertEqual(page.evaluate(SUBMITS, "c1.s1"), {"row": True, "submit": False, "finish": False}, "white space")
        page.click(SUBMIT % "c1.s1", force=True)  # force: Playwright waits for a disabled button
        page.click(FINISH % "c1.s1", force=True)
        self.assertEqual((self.current(page), page.evaluate("document.getElementById('sent').open")), ("c1.s1", False),
                         "a grey button does nothing")
        page.focus(ITEM % "c1.s1" + " > .note")  # a click on a grey button can take the focus from the note
        page.keyboard.type("Too big.")
        self.assertEqual(page.evaluate(SUBMITS, "c1.s1"), {"row": True, "submit": True, "finish": True})
        page.fill(ITEM % "c1.s1" + " > .note", "")
        self.assertEqual(page.evaluate(SUBMITS, "c1.s1"), {"row": True, "submit": False, "finish": False}, "the note is empty again")
        page.keyboard.type("Too big.")
        page.click(DISAPPROVE % "c1.s1")
        self.assertFalse(page.evaluate(SUBMITS, "c1.s1")["row"], "a second click on Disapprove removes the mark")
        page.click(DISAPPROVE % "c1.s1")
        self.assertEqual(page.evaluate(SUBMITS, "c1.s1"), {"row": True, "submit": True, "finish": True}, "the note stays in its box")
        page.click(APPROVE % "c1.s1")
        self.assertFalse(page.evaluate(SUBMITS, "c1.s1")["row"], "Approve replaces the Disapprove")

    def test_a_submit_button_with_no_note_is_grey(self):
        # Before this test, only screenshots showed the grey look of the two buttons.
        page = self.open()
        self.on(page, DISAPPROVE, "c1.s1")
        look = "selector => { const style = getComputedStyle(document.querySelector(selector)); return [style.opacity, style.cursor, style.color]; }"
        grey = [page.evaluate(look, button % "c1.s1") for button in (SUBMIT, FINISH)]
        self.assertEqual([found[:2] for found in grey], [["0.5", "default"], ["0.5", "default"]])
        page.keyboard.type("Too big.")
        ready = [page.evaluate(look, button % "c1.s1") for button in (SUBMIT, FINISH)]
        self.assertEqual([found[:2] for found in ready], [["1", "pointer"], ["1", "pointer"]])
        self.assertNotEqual(grey[0][2], ready[0][2], "the text of a grey button has a different color")

    def test_submit_goes_to_the_next_item(self):
        page = self.open()
        self.on(page, DISAPPROVE, "c1.s2")
        page.keyboard.type("Too big.")
        self.tab(page)
        self.assertTrue(page.evaluate("document.activeElement.matches('%s')" % (SUBMIT % "c1.s2")), "Tab from the note")
        page.keyboard.press("Enter")
        self.assertEqual(self.current(page), "c1", "after the last step, its commit item")
        self.assertEqual(self.mark(page, "c1.s2"), {"mark": "no", "approve": "false", "disapprove": "true", "note": "Too big."})
        self.assertEqual(self.counts(page), (0, 1, 20))
        self.assertEqual(page.evaluate("document.activeElement.dataset.id"), "c1", "after Submit, the focus is on the new item")
        page.keyboard.press("Enter")
        self.assertEqual((self.current(page), self.counts(page)), ("c1", (0, 1, 20)), "Enter on the item gives no mark and no move")
        # The next item in list order, also when it is approved already.
        page = self.open(before=stored(1, {"c1.s2": {"mark": "ok", "hash": self.item_hash("c1.s2")}}))
        self.on(page, DISAPPROVE, "c1.s1")
        page.keyboard.type("Why 100?")
        page.click(SUBMIT % "c1.s1")
        self.assertEqual(self.current(page), "c1.s2")

    def test_a_double_click_on_submit_moves_one_item(self):
        # The next item also has a note. Thus, the second click lands on its Submit, which the reader did not see yet.
        page = self.open(before=stored(1, {"c3.s5": {"mark": "no", "note": "Why?", "hash": self.item_hash("c3.s5")}}))
        self.on(page, DISAPPROVE, "c3.s4")
        page.keyboard.type("Too big.")
        here = page.locator(SUBMIT % "c3.s4").bounding_box()
        page.dblclick(SUBMIT % "c3.s4")
        self.assertEqual((self.current(page), self.counts(page)), ("c3.s5", (0, 2, 19)))
        there = page.locator(SUBMIT % "c3.s5").bounding_box()
        self.assertLess(abs(there["y"] - here["y"]), 1, "the test needs the Submit of c3.s5 under the pointer")

    def test_the_second_click_of_a_double_click_does_not_send(self):
        # The second click of a double click on the item before can land on "Submit and end walkthrough" of the last
        # item, which the reader did not see. It must not open the answers and copy them.
        page = self.open(before=stored(1, {"c4": {"mark": "no", "note": "Why?", "hash": self.item_hash("c4")}}))
        self.show(page, "c4")
        box = page.locator(FINISH % "c4").bounding_box()
        page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        page.mouse.down(click_count=2)
        page.mouse.up(click_count=2)
        self.assertFalse(page.evaluate("document.getElementById('sent').open"), "a click with detail 2")
        page.click(FINISH % "c4")
        self.assertTrue(page.evaluate("document.getElementById('sent').open"), "a single click sends")

    def test_submit_and_end_walkthrough_sends_the_answers(self):
        page = self.open(permissions=["clipboard-read", "clipboard-write"])
        self.on(page, APPROVE, "c1.s1")
        self.on(page, DISAPPROVE, "c1.s2")
        page.keyboard.type("Too big.")
        want = self.answers("ok c1.s1", "no c1.s2 Too big.")
        self.assertEqual(self.finish(page, "c1.s2"), want, "all the marks, not only the mark of this item")
        self.assertTrue(page.evaluate("document.querySelector('dialog#sent').matches('[open]:modal')"))
        self.assertEqual(page.evaluate("navigator.clipboard.readText()"), want)
        self.assertEqual(page.text_content("#sent-status"), COPIED)
        self.close_answers(page)
        self.assertEqual(self.current(page), "c1.s2", "the page stays at the item")

    def test_the_last_item_has_only_submit_and_end(self):
        page = self.open()
        self.on(page, DISAPPROVE, "c4")
        page.keyboard.type("Why?")
        self.assertEqual(page.evaluate(SUBMITS, "c4"), {"row": True, "submit": None, "finish": True})
        ids = page.eval_on_selector_all("article.item", "items => items.map(e => e.dataset.id)")
        self.assertEqual([i for i in ids if page.evaluate(SUBMITS, i)["submit"] is None], ["c4"], "only the last item")
        self.assertEqual(self.finish(page, "c4"), self.answers("no c4 Why?"))

    def test_marks_and_notes_stay_after_a_reload(self):
        page = self.open()
        self.on(page, APPROVE, "c1.s1")
        self.on(page, DISAPPROVE, "c2.s1")  # with no note
        self.on(page, DISAPPROVE, "c1.s2")
        page.keyboard.type("Too big.")  # the page keeps the note at once: the reload comes with the focus still in the note
        page.reload()
        self.assertEqual(self.mark(page, "c1.s1"), {"mark": "ok", "approve": "true", "disapprove": "false", "note": None})
        self.assertEqual(self.mark(page, "c1.s2"), {"mark": "no", "approve": "false", "disapprove": "true", "note": "Too big."})
        self.assertEqual(self.mark(page, "c2.s1"), {"mark": None, "approve": "false", "disapprove": "true", "note": ""})
        self.assertEqual(self.counts(page), (1, 1, 19))

    def test_a_reload_keeps_the_place(self):
        # At load, the first item that is not approved becomes current, and the marks of this version count.
        page = self.open()
        for item_id in ("branch", "c1.s1", "c1.s2"):
            self.on(page, APPROVE, item_id)
        page.reload()
        settle(page)
        self.assertEqual(self.current(page), "c1")

    def test_a_reload_shows_the_item_you_looked_at(self):
        page = self.open()
        self.show(page, "c3.s4")
        self.assertEqual(page.evaluate("localStorage.getItem('walkthrough:fixture:v1:at')"), "c3.s4")
        page.reload()
        self.assertEqual((self.current(page), page.input_value("#jump")), ("c3.s4", "c3.s4"))

    def test_a_place_that_is_not_an_item(self):
        page = self.open(before="localStorage.setItem('walkthrough:fixture:v1:at', 'c9.s9');")
        self.assertEqual(self.current(page), "branch")
        page = self.open(before="localStorage.setItem('walkthrough:fixture:v2:at', 'c3.s4');")
        self.assertEqual(self.current(page), "branch", "the place of another version")

    def test_marks_of_another_version_are_not_used(self):
        page = self.open(before=stored(2, {"c1.s1": {"mark": "ok", "hash": self.item_hash("c1.s1")}})
                         + stored(1, {"c1.s2": {"mark": "ok", "hash": self.item_hash("c1.s2")}}))
        self.assertEqual(self.mark(page, "c1.s1"), {"mark": None, "approve": "false", "disapprove": "false", "note": None})
        self.assertEqual(self.mark(page, "c1.s2")["mark"], "ok", "the marks of version 1")
        self.assertEqual(self.counts(page), (1, 0, 20))

    def test_a_mark_for_changed_code_is_dropped(self):
        page = self.open(before=stored(1, {
            "c1.s1": {"mark": "ok", "hash": "0"},
            "c1.s2": {"mark": "ok", "hash": self.item_hash("c1.s2")},
            # A pick needs its option on the page, and the fixture has no options.
            "c2.s1": {"mark": "pick", "option": 1, "hash": self.item_hash("c2.s1")}}))
        self.assertEqual(self.mark(page, "c1.s1"), {"mark": None, "approve": "false", "disapprove": "false", "note": None})
        self.assertIsNone(self.mark(page, "c2.s1")["mark"])
        self.assertEqual(self.mark(page, "c1.s2")["mark"], "ok", "a mark for the code of the page")
        self.assertEqual(self.counts(page), (1, 0, 20))

    def test_keys(self):
        page = self.open()
        self.assertEqual(self.current(page), "branch")
        page.keyboard.press("j")
        page.keyboard.press("j")
        settle(page)
        self.assertEqual(self.current(page), "c1.s2")
        self.assertEqual(page.evaluate("scrollY"), 0)
        for key in ("Meta+a", "Control+a"):
            page.keyboard.press(key)
            self.assertIsNone(self.mark(page, "c1.s2")["mark"], key)
        page.keyboard.press("a")
        self.assertEqual((self.mark(page, "c1.s2")["mark"], self.current(page)), ("ok", "c1"), "a approves and goes to the next item")
        page.keyboard.press("k")
        page.keyboard.press("a")
        self.assertEqual((self.mark(page, "c1.s2")["mark"], self.current(page)), ("ok", "c1"), "a key is not a toggle")
        page.keyboard.press("k")
        page.keyboard.press("k")
        settle(page)
        self.assertEqual(self.current(page), "c1.s1")
        page.keyboard.press("d")
        self.assertEqual(page.evaluate(NOTE_FOCUS), "c1.s1")
        page.keyboard.press("j")
        settle(page)
        self.assertEqual(self.current(page), "c1.s1", "j in a note is a letter of the note")
        self.assertEqual(self.mark(page, "c1.s1"), {"mark": "no", "approve": "false", "disapprove": "true", "note": "j"})
        self.tab(page)  # out of the note
        page.keyboard.press("d")
        self.assertEqual(page.evaluate(NOTE_FOCUS), "c1.s1", "d on a Disapprove focuses its note again")
        self.assertEqual(self.mark(page, "c1.s1"), {"mark": "no", "approve": "false", "disapprove": "true", "note": "j"})
        self.send(page)
        self.tab(page)  # from the answers to Close
        page.keyboard.press("a")
        page.keyboard.press("j")
        self.assertEqual((self.current(page), self.mark(page, "c1.s1")["mark"]), ("c1.s1", "no"), "a key while the answers are open")
        self.close_answers(page)
        page.focus("#jump")
        for key in "jkad":
            page.keyboard.press(key)
        self.assertEqual((self.current(page), self.mark(page, "c1.s1")["mark"]), ("c1.s1", "no"), "a key in the dropdown")

    def test_n_shows_the_next_item_that_needs_a_mark(self):
        page = self.open()
        for item_id in ("c1.s1", "c1.s2", "c1"):
            self.on(page, APPROVE, item_id)
        self.show(page, "branch")
        page.keyboard.press("n")
        self.assertEqual(self.current(page), "c2.s1", "n goes over the items that have an Approve")
        # A Disapprove counts only when its note has text. c2.s2 gets a note, and c2.s3 gets a Disapprove with no note.
        self.on(page, DISAPPROVE, "c2.s2")
        page.keyboard.type("Why?")
        self.on(page, DISAPPROVE, "c2.s3")
        self.show(page, "c2.s1")
        page.evaluate("document.activeElement.blur()")
        page.keyboard.press("n")
        self.assertEqual(self.current(page), "c2.s3", "n goes over a Disapprove with a note, and stops at one with no note")
        self.show(page, "c4")
        page.keyboard.press("n")
        self.assertEqual(self.current(page), "branch", "after the last item, n starts from the first item")
        for key in ("Meta+n", "Control+n", "Alt+n"):
            page.keyboard.press(key)
            self.assertEqual(self.current(page), "branch", key)
        self.on(page, DISAPPROVE, "branch")
        page.keyboard.press("n")
        self.assertEqual((self.current(page), self.mark(page, "branch")["note"]), ("branch", "n"), "n in a note is a letter of the note")

    def test_n_stays_when_no_item_needs_a_mark(self):
        marks = {entry["id"]: {"mark": "ok", "note": "", "hash": entry["hash"]}
                 for entry in [self.data["branch"]] + [i for s in self.data["sections"] for i in s["steps"] + [s["commit"]]]}
        page = self.open(before=stored(1, marks))
        self.assertEqual((self.counts(page), self.current(page)), ((21, 0, 0), "branch"))
        self.show(page, "c2.s2")
        page.keyboard.press("n")
        self.assertEqual(self.current(page), "c2.s2")

    def test_n_goes_over_an_item_with_an_approval_of_an_earlier_version(self):
        def approve_two(review):
            text = fixture.marks(review, "ok c1.s1 c1.s2")
            review_answers.record(review, review_answers.parse(text), text)

        page = self.open(self.variant("approved-before", approve_two))
        self.assertEqual((self.counts(page), self.current(page)), ((2, 0, 19), "branch"))
        page.keyboard.press("n")
        self.assertEqual(self.current(page), "c1", "the two steps have an approval, and the commit item has no mark")

    def test_the_list_of_the_keys(self):
        page = self.open()
        is_open = "() => document.getElementById('keys').open"
        height = "() => document.getElementById('top').offsetHeight"
        closed = page.evaluate(height)
        self.assertFalse(page.evaluate(is_open))
        self.assertFalse(page.locator("#keys ul").is_visible())
        page.click("#keys > summary")
        self.assertTrue(page.evaluate(is_open))
        self.assertTrue(page.locator("#keys ul").is_visible())
        self.assertEqual(page.locator("#keys li kbd").all_text_contents(), ["j", "k", "n", "a", "d", "?"])
        self.assertEqual(page.locator("#keys li").all_text_contents(), [
            "j the next item", "k the item before", "n the next item with no mark", "a Approve, then the next item",
            "d Disapprove", "? this list"])
        self.assertEqual(page.evaluate(height), closed, "the list is below the header, and the header keeps its height")
        page.keyboard.press("j")
        self.assertEqual((self.current(page), page.evaluate(is_open)), ("c1.s1", True), "the keys operate while the list shows")
        page.keyboard.press("Escape")
        self.assertFalse(page.evaluate(is_open))
        page.keyboard.press("?")
        self.assertTrue(page.evaluate(is_open), "? shows the list")
        page.keyboard.press("?")
        self.assertFalse(page.evaluate(is_open), "? hides the list")
        page.keyboard.press("?")
        page.click("#steps")
        self.assertFalse(page.evaluate(is_open), "a click at a different place hides the list")
        self.on(page, DISAPPROVE, "c1.s1")
        page.keyboard.press("?")
        self.assertEqual((page.evaluate(is_open), self.mark(page, "c1.s1")["note"]), (False, "?"), "? in a note is a character of the note")

    def test_the_list_of_the_keys_is_in_the_window_at_each_width(self):
        for size in (WIDE, NARROW, (390, 800)):
            with self.subTest(size=size):
                page = self.open(size=size)
                page.click("#keys > summary")
                box = page.locator("#keys ul").bounding_box()
                self.assertGreaterEqual(box["x"], 0)
                self.assertLessEqual(box["x"] + box["width"], size[0])
                header = page.locator("#top").bounding_box()
                self.assertGreaterEqual(box["y"], header["y"] + header["height"] - 1, "below the header")
                focus = page.evaluate("() => { document.querySelector('#keys > summary').focus(); return getComputedStyle(document.querySelector('#keys > summary')).cursor; }")
                self.assertEqual(focus, "pointer")

    def test_a_touch_screen_has_no_list_of_the_keys(self):
        # The keys are for a keyboard. On a phone, the switch would also put Send on one more row of the header.
        phone = self.open(size=(390, 800), has_touch=True, is_mobile=True)
        self.assertTrue(phone.evaluate("matchMedia('(pointer: coarse)').matches"))
        self.assertFalse(phone.locator("#keys").is_visible())
        self.assertTrue(self.open(size=(390, 800)).locator("#keys > summary").is_visible())

    def test_send_shows_and_copies_the_answers(self):
        page = self.open(permissions=["clipboard-read", "clipboard-write"])
        for item_id in ("c1", "c1.s1", "branch"):  # the answers give them in page order
            self.on(page, APPROVE, item_id)
        self.on(page, DISAPPROVE, "c1.s2")
        page.keyboard.type("Too big.")
        page.keyboard.press("Enter")
        page.keyboard.type("Split it.")
        text = self.send(page)
        want = self.answers("ok branch c1.s1 c1", "no c1.s2 Too big.\\nSplit it.")
        self.assertTrue(page.evaluate("document.querySelector('dialog#sent').matches('[open]:modal')"))
        self.assertEqual(text, want)
        self.assertEqual(page.evaluate("navigator.clipboard.readText()"), want)
        self.assertEqual(page.text_content("#sent-status"), COPIED)
        self.assertTrue(page.evaluate(ALL_SELECTED))
        page.click("#sent-close")
        self.assertFalse(page.evaluate("document.getElementById('sent').open"))
        page.click("#send")
        self.close_answers(page)  # Escape also closes the dialog

    def test_send_when_the_page_cannot_copy(self):
        # Without navigator.clipboard, the copy command copies the selected answers.
        page = self.open(before=NO_WRITE_TEXT, permissions=["clipboard-read", "clipboard-write"])
        page.evaluate("Clipboard.prototype.writeText.call(navigator.clipboard, 'not the answers')")
        self.on(page, APPROVE, "c1.s1")
        text = self.send(page)
        self.assertEqual(page.text_content("#sent-status"), COPIED)
        self.assertEqual(page.evaluate("navigator.clipboard.readText()"), text)
        # When the copy command also fails, the user copies the selected text.
        page = self.open(before=NO_COPY)
        self.on(page, APPROVE, "c1.s1")
        self.assertEqual(self.send(page), self.answers("ok c1.s1"))
        self.assertEqual(page.text_content("#sent-status"), NOT_COPIED)
        self.assertTrue(page.evaluate(ALL_SELECTED))
        self.assertEqual(page.evaluate("copies"), ["writeText", "copy"])

    def test_a_note_stays_on_one_line(self):
        # A typed note with lines, a backslash, and the text of an answer; and a kept note with CR LF and CR.
        page = self.open(before=stored(1, {"c3.s8": {"mark": "no", "note": "a\r\nb\rc", "hash": self.item_hash("c3.s8")}}))
        self.on(page, DISAPPROVE, "c2.s3")
        page.keyboard.type('  Why "\\"?')
        page.keyboard.press("Enter")
        page.keyboard.press("Enter")
        page.keyboard.type("ok c1.s1  ")
        page.keyboard.press("Enter")
        self.assertEqual(self.send(page), self.answers('no c2.s3 Why "\\\\"?\\n\\nok c1.s1', 'no c3.s8 a\\nb\\nc'))

    def test_send_is_disabled_without_marks(self):
        page = self.open()
        self.assertEqual(page.text_content("#send"), "Send")
        self.assertTrue(page.is_disabled("#send"))
        self.on(page, APPROVE, "c3.s4")
        self.assertTrue(page.is_enabled("#send"))

    def test_without_storage(self):
        page = self.open()
        self.assertFalse(page.is_visible("#store-warning"))
        page = self.open(before=NO_STORAGE)
        self.assertTrue(page.is_visible("#store-warning"))
        self.assertEqual(page.text_content("#store-warning"),
                         "This browser does not keep your marks. Send them before you close the page.")
        self.assertEqual(self.current(page), "branch")
        self.on(page, APPROVE, "c1.s1")
        self.assertEqual(self.mark(page, "c1.s1")["mark"], "ok")
        self.assertEqual(self.counts(page), (1, 0, 20))
        # A browser that reads but cannot write: moving between items shows no warning, and the warning comes
        # with the first mark.
        page = self.open(before=FULL_STORAGE)
        self.assertFalse(page.is_visible("#store-warning"))
        self.show(page, "c1.s2")
        self.assertFalse(page.is_visible("#store-warning"), "the warning is about the marks, not the place")
        self.on(page, APPROVE, "c1.s1")
        self.assertTrue(page.is_visible("#store-warning"))
        self.assertEqual(self.mark(page, "c1.s1")["mark"], "ok")


class OptionTest(PageTest):
    """Version 2 of the fixture page (`fixture.with_options`): the thread, the options, and the picks."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.page_path = fixture.with_options(cls.folder)
        cls.data = page_data(cls.page_path)
        cls.head = blob_at(cls.shas["repo"], cls.shas["c4"], "app.py").decode("utf-8")

    def highlighted(self, page):
        return page.eval_on_selector_all("#code-lines .ln.hl .src", TEXTS)

    def test_the_page_removes_the_kept_marks_of_the_older_versions(self):
        # The browser keeps the marks and the place of each version with no time limit. When the page of version 2
        # is there, `answers` recorded the marks of version 1. Thus, the page of version 2 removes what the browser
        # keeps for the versions before it, and nothing else.
        mark = {"c2.s1": {"mark": "ok", "note": "", "hash": self.item_hash("c2.s1")}}
        older = {"walkthrough:fixture:v1": json.dumps(mark), "walkthrough:fixture:v1:at": "c1.s1", "walkthrough:fixture:v0": "{}"}
        stay = {"walkthrough:fixture:v2": json.dumps(mark), "walkthrough:fixture:v2:at": "c2.s1",
                "walkthrough:fixture:v3": "{}",          # a later version: not a key of an older page
                "walkthrough:fixture:v1x": "x", "walkthrough:fixture:v1:atx": "x", "walkthrough:fixture:vv1": "x",
                "walkthrough:fixture2:v1": "{}", "walkthrough:other:v1": "{}",   # other reviews
                "walkthrough:removed": "0", "not-of-the-page": "1"}
        before = "".join("localStorage.setItem(%s, %s);\n" % (json.dumps(key), json.dumps(value))
                         for key, value in {**older, **stay}.items())
        page = self.open(before=before)
        kept = page.evaluate("() => Object.fromEntries(Object.keys(localStorage).sort().map(key => [key, localStorage.getItem(key)]))")
        self.assertEqual(kept, dict(sorted(stay.items())))
        self.assertEqual((self.current(page), self.mark(page, "c2.s1")["mark"]), ("c2.s1", "ok"), "the marks of this version stay")

    def test_the_page_keeps_the_older_marks_of_a_review_with_the_same_name(self):
        # The name of a review is a date and the name of a branch. Thus, two repositories can have a review with the
        # same name, and the browser keeps the marks of the two reviews with the same keys. Older marks with no item
        # of this page are not marks of this review: the user can have marks there that are not sent. They stay.
        other = {"c2.s1": {"mark": "no", "note": "Not sent", "hash": "0" * 16},          # the ID of an item, other code
                 "c9.s9": {"mark": "ok", "note": "", "hash": self.item_hash("c2.s1")}}   # the code of an item, other ID
        stay = {"walkthrough:fixture:v1": json.dumps(other), "walkthrough:fixture:v1:at": "c9.s9"}
        # The version before that has one mark for an item of this page: these are the marks of this review.
        mine = {"c2.s1": {"mark": "no", "note": "Sent", "hash": "0" * 16},
                "c1.s1": {"mark": "ok", "note": "", "hash": self.item_hash("c1.s1")}}
        older = {"walkthrough:fixture:v0": json.dumps(mine), "walkthrough:fixture:v0:at": "c1.s1"}
        before = "".join("localStorage.setItem(%s, %s);\n" % (json.dumps(key), json.dumps(value))
                         for key, value in {**older, **stay}.items())
        page = self.open(before=before)
        kept = page.evaluate("() => Object.fromEntries(Object.keys(localStorage).sort().map(key => [key, localStorage.getItem(key)]))")
        self.assertEqual({key: value for key, value in kept.items() if not key.startswith("walkthrough:fixture:v2")}, stay)

    def test_the_page_removes_older_entries_that_have_no_marks(self):
        # An entry with no marks has no mark that the user can lose: the page removes it, and the place of its version.
        # The place of a version with no entry for its marks also goes.
        for text in ("not JSON", "[]", "null", "{}", "5", '"text"', None):
            with self.subTest(text):
                older = {"walkthrough:fixture:v0": "{}", "walkthrough:fixture:v0:at": "c9.s9", "walkthrough:fixture:v1:at": "c9.s9"}
                if text is not None:
                    older["walkthrough:fixture:v1"] = text
                before = "".join("localStorage.setItem(%s, %s);\n" % (json.dumps(key), json.dumps(value)) for key, value in older.items())
                page = self.open(before=before)
                kept = page.evaluate("() => Object.keys(localStorage).filter(key => !key.startsWith('walkthrough:fixture:v2'))")
                self.assertEqual(kept, [])

    def test_an_older_entry_with_values_that_are_not_marks_stays(self):
        # The entry of version 0 has IDs of items, and their values are not marks. It stays, and the page continues
        # with the entry of version 1.
        mine = {"c1.s1": {"mark": "ok", "note": "", "hash": self.item_hash("c1.s1")}}
        entries = {"walkthrough:fixture:v0": json.dumps({"c1.s1": None, "c2.s1": 5}), "walkthrough:fixture:v1": json.dumps(mine)}
        before = "".join("localStorage.setItem(%s, %s);\n" % (json.dumps(key), json.dumps(value)) for key, value in entries.items())
        page = self.open(before=before)
        kept = page.evaluate("() => Object.keys(localStorage).filter(key => !key.startsWith('walkthrough:fixture:v2'))")
        self.assertEqual(kept, ["walkthrough:fixture:v0"])

    def test_the_page_operates_when_the_browser_does_not_remove_the_older_marks(self):
        broken = "Storage.prototype.removeItem = () => { throw new DOMException('denied', 'SecurityError'); };"
        page = self.open(before=stored(1, {}) + broken)
        self.assertEqual(self.current(page), "branch")
        self.on(page, APPROVE, "c2.s1")
        self.assertEqual(self.mark(page, "c2.s1")["mark"], "ok")
        self.assertTrue(page.is_hidden("#store-warning"))

    def test_the_arrows_in_the_view_of_an_option_step(self):
        # The step of option 1 gets one more edit, far from its first edit: its view has two changes.
        def two_edits(review):
            step = review["items"]["c1.s1"]["thread"][-1]["options"][0]["steps"][0]
            step["edits"].append({"old": "    return 130\n", "new": "    return 1300\n"})

        page = self.open(self.variant("option-two-changes", two_edits))
        self.show(page, "c1.s1")
        self.assertFalse(page.is_visible("#code-nav"), "the step of the item has one change")
        page.click(OSTEP % ("c1.s1", 1, 1))
        self.assertEqual(page.get_attribute("#code", "data-view"), "option")
        self.assertEqual(page.evaluate(ARROWS), ["Change 1 of 2", "true", "false"])
        page.click("#code-next")
        self.assertEqual((self.current(page), page.evaluate(ARROWS)), ("c1.s1", ["Change 2 of 2", "false", "true"]))
        self.assertEqual(self.highlighted(page), ["    return 1000", "    return 1300"])
        self.assertTrue(page.locator("#code-lines .ln.hl").nth(1).evaluate(IN_VIEW))
        page.click(OSTEP % ("c1.s1", 1, 1))
        self.assertFalse(page.is_visible("#code-nav"), "the view of the item again")

    def test_the_thread_and_the_options(self):
        page = self.open()
        item = ITEM % "c1.s1"
        self.assertEqual(page.eval_on_selector_all(item + " .thread > *", TEXTS),
                         ["You (v1): Why 100?", "Claude (v2): The tests need a large value."])
        self.assertEqual(page.eval_on_selector(item, "a => [...a.children].slice(-2).map(e => e.className)"), ["thread", "options"])
        self.assertEqual(page.locator(item + " .option").count(), 2)
        self.assertEqual(page.eval_on_selector_all(item + " .option > .oname", TEXTS), ["Option 1", "Option 2"])
        self.assertEqual(page.locator(item + " .pos").count(), 1, "only the position of the item has the class pos")
        self.assertEqual(page.eval_on_selector_all(item + " .option > .text", TEXTS), ["Return 1000.", "Add a constant."])
        self.assertEqual(page.eval_on_selector_all(OPTION % ("c1.s1", 2) + " .ostep > .text", TEXTS), ["Add ONE.", "Use ONE."])
        self.assertEqual(page.eval_on_selector_all(item + " .option > .pick", TEXTS), ["Pick option 1", "Pick option 2"])
        # A click on an option step makes its item current, and the panel shows the file at the head with the option.
        self.assertEqual(self.current(page), "branch")
        self.on(page, OSTEP, "c1.s1", 1, 1)
        self.assertEqual(self.current(page), "c1.s1")
        want = self.head.replace("    return 100\n", "    return 1000\n")
        self.assertEqual(page.evaluate(PANEL)["src"], [shown(line) for line in lines(want)])
        self.assertEqual(self.highlighted(page), ["    return 1000"])
        self.assertEqual(page.locator('#code-lines button.cut[data-lines="1"]').count(), 1)
        self.assertEqual(page.get_attribute(OSTEP % ("c1.s1", 1, 1), "aria-pressed"), "true")
        self.assertIn("option 1, step 1 of 1", page.text_content("#code-file"))
        # The second step of option 2 starts after its first step.
        self.on(page, OSTEP, "c1.s1", 2, 2)
        self.assertEqual(page.evaluate(PANEL)["src"], [shown(line) for line in review_page.rebuild_option(self.data, "c1.s1", 2, 2)])
        self.assertEqual(self.highlighted(page), ["    return ONE"])
        self.assertEqual(page.get_attribute(OSTEP % ("c1.s1", 1, 1), "aria-pressed"), "false")
        # A second click on the option step that the panel shows brings back the step itself.
        self.on(page, OSTEP, "c1.s1", 2, 2)
        self.assertEqual(page.evaluate(PANEL)["src"], [shown(line) for line in review_page.rebuild(self.data, "c1", "app.py", 1)])
        self.assertEqual(page.text_content("#code-file"), "app.py")
        self.assertEqual(page.locator('.ostep[aria-pressed="true"]').count(), 0)
        # Another current item also brings back the item's own view.
        self.on(page, OSTEP, "c1.s1", 2, 1)
        self.show(page, "c1.s2")
        self.show(page, "c1.s1")
        self.assertEqual(page.text_content("#code-file"), "app.py")
        self.assertEqual(page.locator('.ostep[aria-pressed="true"]').count(), 0)

    def test_an_option_step_in_a_narrow_window(self):
        # Below 900 px the panel goes just after the option step that it shows, and the step stays where it was.
        page = self.open(size=NARROW)
        self.show(page, "c1.s1")
        step = page.locator(OSTEP % ("c1.s1", 2, 2))
        step.scroll_into_view_if_needed()
        top = step.evaluate("e => e.getBoundingClientRect().top")
        step.click()
        self.assertEqual(self.current(page), "c1.s1")
        self.assertTrue(step.evaluate("e => e.nextElementSibling === document.getElementById('code')"))
        self.assertAlmostEqual(step.evaluate("e => e.getBoundingClientRect().top"), top, delta=1)
        self.assertEqual(self.highlighted(page), ["    return ONE"])
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), NARROW[0])
        step.click()
        self.assertTrue(page.evaluate("document.querySelector('%s > .text').nextElementSibling === document.getElementById('code')"
                                      % (ITEM % "c1.s1")))
        self.assertAlmostEqual(step.evaluate("e => e.getBoundingClientRect().top"), top, delta=1)

    def test_pick_an_option(self):
        page = self.open()
        self.assertEqual(self.counts(page), (0, 3, 18))
        self.on(page, PICK, "c1.s1", 2)
        self.assertEqual(self.mark(page, "c1.s1"), {"mark": "pick", "approve": "false", "disapprove": "false", "note": None})
        self.assertEqual([page.get_attribute(PICK % ("c1.s1", n), "aria-pressed") for n in (1, 2)], ["false", "true"])
        self.assertEqual(self.counts(page), (1, 2, 18))
        self.assertEqual(self.current(page), "c1.s2", "a pick is an approval: it goes to the next item")
        self.assertEqual(self.send(page), self.answers("pick c1.s1 2"))
        self.close_answers(page)
        page.reload()
        self.assertEqual(self.mark(page, "c1.s1")["mark"], "pick", "the pick stays after a reload")
        self.assertEqual(page.get_attribute(PICK % ("c1.s1", 2), "aria-pressed"), "true")
        # Approve replaces the pick, and a pick replaces Disapprove.
        self.on(page, APPROVE, "c1.s1")
        self.assertEqual(self.mark(page, "c1.s1"), {"mark": "ok", "approve": "true", "disapprove": "false", "note": None})
        self.assertEqual(page.get_attribute(PICK % ("c1.s1", 2), "aria-pressed"), "false")
        self.on(page, DISAPPROVE, "c1.s1")
        page.keyboard.type("Neither.")
        self.on(page, PICK, "c1.s1", 1)
        self.assertEqual(self.mark(page, "c1.s1"), {"mark": "pick", "approve": "false", "disapprove": "false", "note": None})
        self.assertEqual(self.send(page), self.answers("pick c1.s1 1"))
        self.close_answers(page)
        # A second click on the pressed pick removes the mark, and the item stays.
        self.on(page, PICK, "c1.s1", 1)
        self.assertEqual(self.mark(page, "c1.s1"), {"mark": None, "approve": "false", "disapprove": "false", "note": None})
        self.assertEqual(self.counts(page), (0, 3, 18))
        self.assertEqual(self.current(page), "c1.s1")

    def test_a_kept_pick_needs_the_same_option(self):
        # A kept pick also keeps the hash of its option. If Claude builds version 2 again with another option 2 before
        # the user sends, the pick is dropped: it would approve code that the user did not see.
        option_hash = self.data["sections"][0]["steps"][0]["options"][1]["hash"]
        path = self.variant("rebuilt", lambda review: None)
        folder = os.path.dirname(path)
        page = self.open(path)
        self.on(page, PICK, "c1.s1", 2)
        self.assertEqual(page.evaluate("JSON.parse(localStorage.getItem('walkthrough:rebuilt:v2'))")["c1.s1"]["optionHash"],
                         option_hash)
        review_page.build(folder)
        page.reload()
        self.assertEqual(self.mark(page, "c1.s1")["mark"], "pick", "a build with the same options keeps the pick")
        review = review_file.load(folder)
        review["items"]["c1.s1"]["thread"][-1]["options"][1]["text"] = "Add the constant ONE."
        review_file.save(folder, review)
        review_page.build(folder)
        page.reload()
        self.assertEqual(self.mark(page, "c1.s1"), {"mark": None, "approve": "false", "disapprove": "false", "note": None})
        self.assertEqual(page.get_attribute(PICK % ("c1.s1", 2), "aria-pressed"), "false")
        self.assertEqual(self.counts(page), (0, 3, 18))
        # A kept pick without the hash of its option is dropped too.
        page = self.open(before=stored(2, {"c1.s1": {"mark": "pick", "option": 2, "hash": self.item_hash("c1.s1")}}))
        self.assertIsNone(self.mark(page, "c1.s1")["mark"])

    def test_the_focus_and_the_sticky_header(self):
        # The focus on a button under the sticky header brings the button out below the header. An item with
        # options is taller than this window, thus the page can scroll its Approve button under the header.
        page = self.open(size=(1280, 400))
        self.show(page, "c1.s1")
        approve_top = "document.querySelector('%s').getBoundingClientRect().top" % (APPROVE % "c1.s1")
        header_bottom = "document.getElementById('top').getBoundingClientRect().bottom"
        page.evaluate("window.scrollBy(0, %s - 20)" % approve_top)
        settle(page)
        self.assertLess(page.evaluate(approve_top), page.evaluate(header_bottom), "the test needs the button under the header")
        page.focus(APPROVE % "c1.s1")
        self.assertGreaterEqual(page.evaluate("document.activeElement.getBoundingClientRect().top"), page.evaluate(header_bottom))

    def test_options_of_a_commit_message_and_a_branch_name(self):
        page = self.open()
        messages = ITEM % "c1" + " .option > .message > pre"
        self.assertEqual(page.eval_on_selector_all(messages, TEXTS),
                         ["Change f1 and add extra()\n\nf1 returns 100. extra() returns 0.", "Update app.py"])
        self.assertTrue(page.eval_on_selector(messages, FONT)["family"].startswith("ui-monospace"),
                        "an alternative of a commit message shows in the font of the code")
        self.assertEqual(page.eval_on_selector_all(ITEM % "branch" + " .option > .text", TEXTS), ["f1-and-extra", "app-changes"])
        self.assertEqual(page.locator(".option .ostep").count(), 3, "only the options of a step have steps")
        self.on(page, PICK, "c1", 1)
        self.on(page, PICK, "branch", 1)
        self.assertEqual(self.send(page), self.answers("pick branch 1", "pick c1 1"))
        self.close_answers(page)
        page.evaluate("localStorage.removeItem('walkthrough:fixture:v2:at')")  # the rule at load, not the stored place
        page.reload()
        settle(page)
        self.assertEqual(self.current(page), "c1.s1", "a pick counts as approved at load")

    def test_the_thread_texts(self):
        # A pick, and an approval of the code of a pick, on a copy of the review at version 3.
        def at_version_3(review):
            review["version"] = 3
            option = review["items"]["c1.s1"]["thread"][-1]["options"][1]
            review["items"]["c1.s1"]["thread"].append({"version": 2, "answer": "pick", "option": 2, "hash": "0", "picked": option})
            review["items"]["c1.s2"] = {"thread": [{"version": 3, "answer": "auto", "item": "c1.s1", "option": 2, "hash": "0"}]}
        page = self.open(self.variant("version-3", at_version_3))
        self.assertEqual(page.eval_on_selector_all(ITEM % "c1.s1" + " .thread > *", TEXTS),
                         ["You (v1): Why 100?", "Claude (v2): The tests need a large value.", "You picked option 2 (v2)"])
        self.assertEqual(page.eval_on_selector_all(ITEM % "c1.s2" + " .thread > *", TEXTS),
                         ["You picked this code: option 2 of c1.s1 (v3)"])
        self.assertEqual(page.locator(".option").count(), 0, "the options of version 2 are not options of version 3")

    def test_check_page_with_options(self):
        result = subprocess.run([sys.executable, CHECK_PAGE, self.page_path], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r"^16 steps match\. 3 option steps match\. No script errors\. No network requests\. "
                                        r"\d+\.\d KB\.\n$")

    def test_an_option_step_has_colors(self):
        page = self.open()
        self.on(page, OSTEP, "c1.s1", 1, 1)  # option 1: return 1000
        self.assertIn(["t-number", "1000"], page.evaluate(HL_PIECES))
        self.on(page, OSTEP, "c1.s1", 2, 2)  # option 2, step 2: return ONE, where the file had return 100
        self.assertIn(["t-number", "100"], page.evaluate(REMOVED_PIECES))

    def test_the_switch_is_also_for_an_option_step(self):
        page = self.open()
        self.on(page, OSTEP, "c1.s1", 2, 2)  # option 2, step 2: return ONE, where the file had return 100
        self.assertEqual(page.eval_on_selector_all(REMOVED, TEXTS), ["    return 100"])
        page.click(SWITCH)
        self.assertEqual((page.get_attribute(SWITCH, "aria-pressed"), page.locator(REMOVED).count()), ("false", 0))
        self.on(page, OSTEP, "c1.s1", 1, 1)  # option 1: return 1000
        self.assertEqual(page.locator(REMOVED).count(), 0, "the step of an option starts from the switch")

    def test_option_steps_from_a_text_and_from_nothing(self):
        # The page and rebuild_option agree for each start of an option step: after a section, from a text
        # (run.sh changes only its mode in c3), from nothing (a new file), and after the previous step on the same
        # file, also when steps on other files come between them.
        def more_steps(review):
            review["items"]["c1.s1"]["thread"][-1]["options"][0]["steps"] += [
                {"file": "run.sh", "text": "Stop on errors.", "edits": [{"old": "echo hi\n", "new": "set -e\necho hi\n"}]},
                {"file": "notes.md", "text": "Add notes.", "new": "# Notes\n"},
                {"file": "notes.md", "text": "Add a line.", "edits": [{"old": "# Notes\n", "new": "# Notes\n\nOne.\n"}]},
                {"file": "app.py", "text": "Return 1001.", "edits": [{"old": "    return 1000\n", "new": "    return 1001\n"}]}]
        path = self.variant("starts", more_steps)
        steps = page_data(path)["sections"][0]["steps"][0]["options"][0]["steps"]
        self.assertEqual([step["start"] and list(step["start"]) for step in steps],
                         [["after"], ["text"], None, ["prev"], ["prev"]])
        result = subprocess.run([sys.executable, CHECK_PAGE, path], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(" 7 option steps match.", result.stdout)
        page = self.open(path)
        self.on(page, OSTEP, "c1.s1", 1, 2)
        self.assertEqual(page.evaluate(PANEL), {"src": ["set -e", "echo hi"], "hl": 1})
        self.on(page, OSTEP, "c1.s1", 1, 3)
        self.assertEqual(page.text_content("#code-file"), "notes.md · option 1, step 3 of 5 · new file")
        self.assertEqual(self.highlighted(page), ["# Notes"])

    def check_copy(self, name, script):
        """Run check_page.py on a page that runs `script` after the scripts of the page."""
        return check_page_with(*page_with_script(self.page_path, name, script))

    def test_check_page_reports_a_highlight_on_other_lines(self):
        # A copy of the page that moves the highlight of each panel one row down (or up, at the end of the file).
        # The number of highlighted rows does not change: only their texts show the error.
        moved = ("new MutationObserver(() => { const rows = [...document.querySelectorAll('#code-lines .ln')],"
                 " marked = rows.map(r => r.classList.contains('hl')),"
                 " by = !marked[marked.length - 1] ? 1 : !marked[0] ? -1 : 0;"
                 " rows.forEach((r, i) => r.classList.toggle('hl', !!marked[i - by])); })"
                 ".observe(document.getElementById('code-lines'), {childList: true});")
        result = self.check_copy("moved", moved)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('c1.s1: highlighted line 1 is "", not "    return 100"\n', result.stdout)
        self.assertIn('c1.s1 option 1 step 1: highlighted line 1 is "", not "    return 1000"\n', result.stdout)
        self.assertNotIn("highlighted lines, not", result.stdout)

    def test_check_page_reports_the_removed_lines_of_an_option_step(self):
        # A page that shows the text "gone" in each removed line, also in the panel of a step of an alternative.
        wrong = ("new MutationObserver(() => { for (const s of document.querySelectorAll('#code-lines .removed .src'))"
                 " if (s.textContent !== 'gone') s.textContent = 'gone'; })"
                 ".observe(document.getElementById('code-lines'), {childList: true, subtree: true});")
        result = self.check_copy("gone", wrong)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        lines = result.stdout.splitlines()
        self.assertEqual([line for line in lines if " option " in line],
                         ['c1.s1 option 1 step 1: removed line 1 is "gone", not "    return 100"',
                          'c1.s1 option 2 step 2: removed line 1 is "gone", not "    return 100"'])
        self.assertEqual(len(lines), 8, result.stdout)  # and the six steps of the sections that remove lines

    def test_check_page_reports_another_file_name(self):
        # A copy of the page whose panel shows the name app.js for the file app.py.
        renamed = ("new MutationObserver(() => { const path = document.querySelector('#code-file .path');"
                   " if (path && path.textContent === 'app.py') path.textContent = 'app.js'; })"
                   ".observe(document.getElementById('code-file'), {childList: true, subtree: true});")
        result = self.check_copy("renamed", renamed)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(result.stdout, "".join('%s: the panel shows the file "app.js", not "app.py"\n' % name for name in (
            "c1.s1", "c1.s2", "c4.s1", "c1.s1 option 1 step 1", "c1.s1 option 2 step 1", "c1.s1 option 2 step 2")))

    def test_check_page_reports_a_difference_in_an_option_step(self):
        # A page that highlights one more line in the panel of each option step.
        wrong = ("new MutationObserver(() => { const row = document.querySelector('#code-lines .ln:not(.hl)');"
                 " if (document.getElementById('code').dataset.view === 'option' && row) row.classList.add('hl'); })"
                 ".observe(document.getElementById('code-lines'), {childList: true});")
        result = self.check_copy("wrong-option", wrong)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(result.stdout, "c1.s1 option 1 step 1: 2 highlighted lines, not 1\n"
                                        "c1.s1 option 2 step 1: 4 highlighted lines, not 3\n"
                                        "c1.s1 option 2 step 2: 2 highlighted lines, not 1\n")


class EngineTest(unittest.TestCase):
    """The classes of the tests in a browser. These tests use no browser."""

    def classes(self):
        found, todo = [], [PageTest]
        while todo:
            for item in todo.pop().__subclasses__():
                found.append(item)
                todo.append(item)
        return found

    def test_each_class_of_the_page_has_a_class_in_webkit(self):
        # A new class of tests in Chromium is not complete without its class in WebKit, at the end of this file.
        chromium = [item for item in self.classes() if item.ENGINE == "chromium"]
        self.assertIn(PanelTest, chromium)
        for item in chromium:
            with self.subTest(item.__name__):
                self.assertEqual([sub.__name__ for sub in item.__subclasses__() if sub.ENGINE == "webkit"], ["WebKit" + item.__name__])

    def test_a_class_in_webkit_has_no_test_of_check_page(self):
        loader = unittest.TestLoader()
        for item in self.classes():
            names = [name for name in loader.getTestCaseNames(item) if name.startswith("test_check_page")]
            if item.ENGINE == "chromium":
                continue
            self.assertEqual(names, [], item.__name__)
            self.assertTrue(loader.getTestCaseNames(item), item.__name__)
        self.assertIn("test_check_page_on_the_fixture", loader.getTestCaseNames(PanelTest), "a class in Chromium has them")


class WebKitPanelTest(PanelTest):
    """The tests of PanelTest in WebKit, the engine of Safari."""
    ENGINE = "webkit"


class WebKitRenameTest(RenameTest):
    """The tests of RenameTest in WebKit."""
    ENGINE = "webkit"


class WebKitColorTest(ColorTest):
    """The tests of ColorTest in WebKit."""
    ENGINE = "webkit"


class WebKitMoreColorTest(MoreColorTest):
    """The tests of MoreColorTest in WebKit."""
    ENGINE = "webkit"


class WebKitMarkTest(MarkTest):
    """The tests of MarkTest in WebKit."""
    ENGINE = "webkit"

    def test_a_page_with_the_clipboard_of_the_computer_stops_the_test(self):
        # Without all of PAGE_CLIPBOARD, `open` fails before the test can click: the Send button would write to the
        # clipboard of the computer. The second script replaces only the functions of navigator.clipboard and of
        # document: the functions of the browser stay in the prototypes. Each other script is PAGE_CLIPBOARD without
        # one of its five functions.
        own = ("for (const name of ['writeText', 'readText', 'write', 'read']) navigator.clipboard[name] = () => Promise.resolve('');"
               " document.execCommand = () => true;")
        cases = [("no script", "void 0;"), ("not in the prototypes", own)]
        for name in ("writeText", "readText", "write", "read", "execCommand"):
            script, count = re.subn(r"\b(?:Clipboard|Document)\.prototype\.%s = " % name, "const unused = ", PAGE_CLIPBOARD)
            self.assertEqual(count, 1, name)
            cases.append((name, script))
        for name, script in cases:
            with self.subTest(name):
                with mock.patch(__name__ + ".PAGE_CLIPBOARD", script), self.assertRaises(AssertionError) as caught:
                    self.open()
                self.assertIn("PAGE_CLIPBOARD is not in the page", str(caught.exception))


class WebKitOptionTest(OptionTest):
    """The tests of OptionTest in WebKit."""
    ENGINE = "webkit"


if __name__ == "__main__":
    unittest.main()
