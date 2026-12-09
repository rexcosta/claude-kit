#!/usr/bin/env python3
"""Check the flow data inside a flow-tree page before publishing it.

Usage:
    python3 check_flow.py page.html        # reads the <script type="application/json" id="flow"> block
    python3 check_flow.py flow.json        # or a bare JSON file

Prints errors (the page will break or lie) and warnings (it works, but something
looks off), then a one-line summary. Exits with code 1 when there are errors.
Standard library only.
"""
import argparse
import datetime
import json
import math
import os
import re
import signal
import sys

ICONS = {"tag", "cart", "user", "box", "card", "shield", "check", "home", "search", "list", "form",
         "mail", "lock", "bell", "gear", "chat", "calendar", "upload", "star", "pin", "alert", "phone"}
KINDS = {"main", "detour", "goal"}
PLATFORMS = {"ios", "android", "mac", "web"}
ROLES = {"button", "link", "text field", "checkbox", "radio", "switch", "slider", "tab", "image", "heading",
         "text", "list", "container", "dialog", "alert", "progress", "other"}
INTERACTIVE = {"button", "link", "text field", "checkbox", "radio", "switch", "slider", "tab"}
REQ_KEYS = {"path", "query", "headers", "body"}
# Verbs an exit's act may start with; the page conjugates them in test cases ("Type" -> "the user types").
# Keep in sync with VERBS in assets/flow-tree-template.html.
VERBS = ["Tap", "Double-tap", "Long-press", "Press", "Type", "Enter", "Paste", "Clear", "Select", "Choose", "Pick",
         "Toggle", "Check", "Uncheck", "Swipe", "Scroll", "Drag", "Pull", "Open", "Close", "Change", "Submit", "Scan",
         "Upload", "Copy", "Share", "Allow", "Deny", "Dismiss", "Refresh", "Wait", "Go", "Click", "Double-click",
         "Right-click", "Follow", "Launch", "Reopen", "Return", "Resume", "Receive", "Visit"]
# Verbs of a step on an element with a finger or the pointer, and the word for it in the message about a missing "el".
POINTED = {"Tap": "tapped", "Click": "clicked", "Double-click": "double-clicked", "Right-click": "right-clicked"}
FAIL_CODE = re.compile(r"^(4\d\d|5\d\d|4xx|5xx|timeout|offline|network|error)", re.I)
GENERIC_FAIL = re.compile(r"5\d\d|5xx|network|offline|server error|timeout|any call|every call", re.I)
LOOKS_LIKE_ID = re.compile(r"^[A-Za-z0-9_.{}-]+$")
EV = re.compile(r"^\s*([^\s{}]+)\s*(?:\{([^{}]*)\})?\s*$")   # name {prop, prop: value}
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
GHERKIN_WORD = re.compile(r"^(given|and|when|then|but)\b", re.I)
SERVER_IN_EV = re.compile(r"\b(sent|fired) by the server\b|\(server\)", re.I)
SECRET_KEY = re.compile(r"^(?:.*[_-])?(password|passcode|passwd|pwd|token|secret|otp|pin|cvc|cvv|card_?number|api_?key|"
                        r"authorization|cookie|session(?:_?id|_?token)?|verification_code|reset_code|one_time_code)$", re.I)
SECRET_VALUES = [
    (re.compile(r"eyJ[\w-]{6,}\.[\w-]{6,}\.[\w-]{2,}"), "a JWT"),
    (re.compile(r"\b(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{8,}"), "a secret API key"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "an AWS access key"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"), "a GitHub token"),
    (re.compile(r"\bxox[abpr]-[A-Za-z0-9-]{10,}"), "a Slack token"),
    (re.compile(r"\bAIza[\w-]{30,}"), "a Google API key"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "a private key"),
    (re.compile(r"\bBearer\s+(?!<)[\w.~+/-]{16,}", re.I), "a bearer token"),
]
EMAIL = re.compile(r"[\w.%+-]+@((?:[\w-]+\.)+[A-Za-z]{2,})")
SAFE_EMAIL_DOMAIN = re.compile(r"(^|\.)(example\.(com|org|net)|example|test|invalid|localhost)$", re.I)


def parse_ev(ev):
    """'checkout_started {value, item_count, coupon?}' -> ('checkout_started', {'value', 'item_count'}, {'coupon'}).
    A trailing ? marks a property that is only sometimes sent."""
    m = EV.match(ev or "")
    if not m:
        return None
    keys = [p.split(":", 1)[0].strip() for p in (m.group(2) or "").split(",") if p.strip()]
    return m.group(1), frozenset(k for k in keys if not k.endswith("?")), frozenset(k[:-1] for k in keys if k.endswith("?"))


def events_of(obj):
    """The events of an 'enter', an outcome or a way in, as (ev, by) pairs, by being "app" or "server".
    'ev' is text, or a list of texts and {"ev": ..., "evBy": ...} objects. A text item has the sender of
    its object; an object item has its own evBy, else the sender of its object; the default is "app".
    Items that aren't valid are left out here: event_list_problems() reports them."""
    ev, own = obj.get("ev"), obj.get("evBy")
    items = ev if isinstance(ev, list) else [ev] if isinstance(ev, str) else []
    pairs = []
    for item in items:
        if isinstance(item, str) and item:
            pairs.append((item, "server" if own == "server" else "app"))
        elif isinstance(item, dict) and isinstance(item.get("ev"), str) and item["ev"]:
            pairs.append((item["ev"], "server" if (item.get("evBy") or own) == "server" else "app"))
    return pairs


def event_list_problems(obj):
    """What is wrong with the 'ev' of an object, as messages (none for text or a valid list)."""
    ev = obj.get("ev")
    if ev is None or isinstance(ev, str):
        return []
    if not isinstance(ev, list):
        return ["'ev' must be text or a list"]
    problems = []
    for n, item in enumerate(ev, 1):
        if isinstance(item, str):
            continue
        if not isinstance(item, dict) or not isinstance(item.get("ev"), str):
            problems.append(f"item {n} of 'ev' must be text or an object with a text 'ev'")
        elif item.get("evBy") not in (None, "app", "server"):
            problems.append(f"item {n} of 'ev': evBy must be \"app\" or \"server\"")
    return problems


def is_date(v):
    if not isinstance(v, str) or not DATE.match(v):
        return False
    try:
        datetime.date.fromisoformat(v)
        return True
    except ValueError:
        return False


def luhn(digits):
    total, alt = 0, False
    for ch in reversed(digits):
        d = int(ch) * (2 if alt else 1)
        total += d - 9 if d > 9 else d
        alt = not alt
    return total % 10 == 0


def placeholder(v):
    """True for "<token>", "Bearer <access token>", "••••" and similar stand-ins."""
    s = str(v).strip()
    if s and set(s) <= set("•*xX.-_ "):
        return True
    if "<" in s and ">" in s:
        return re.sub(r"<[^>]*>", "", s).strip().lower() in ("", "bearer", "basic", "token")
    return False
EDGE_KINDS = {"m", "d", "r"}
R, TOP, ROW = 22, 36, 110
WIDTHS = (342, 480)          # tree width on a phone and in the laptop column
FLAT_WIDTHS = (450, 630, 1106)  # width of the horizontal tree in a 720px pane (Tree only: a larger tree; Top and Bottom) and on a laptop
CHAR = 8.2                   # px per character of a 14px semibold label


def load(path):
    text = open(path, encoding="utf-8").read()
    if path.lower().endswith(".json"):
        return json.loads(text)
    m = re.search(r'<script type="application/json" id="flow">(.*?)</script>', text, re.S)
    if not m:
        sys.exit('No <script type="application/json" id="flow"> block found. '
                 'An older page needs its data ported into the template first.')
    return json.loads(m.group(1))


def positions(screens, W):
    cols = min(3, max(s.get("col", 0) for s in screens.values()) + 1)
    xf = [[.5], [.3, .74], [.22, .55, .86]][cols - 1]

    def x(c):
        c = min(c, cols - 1)
        return round(max(76, W * xf[0])) if c == 0 and cols > 1 else round(W * xf[c])
    return {k: (x(s.get("col", 0)), TOP + s.get("row", 0) * ROW) for k, s in screens.items()}


def geometry(screens, edges, W):
    """Mirror the page's drawing: node centres, and each edge as straight segments."""
    pos = positions(screens, W)

    def blocked(a, b):
        (px, py), (qx, qy) = pos[a], pos[b]
        return any(k not in (a, b) and pos[k][0] == px and min(py, qy) < pos[k][1] < max(py, qy) for k in screens)

    def outer(a, b, via):
        if via in ("left", "right"):
            return via
        if pos[a][0] == pos[b][0] and (pos[b][1] < pos[a][1] or blocked(a, b)):
            return "left" if pos[a][0] < W / 2 else "right"
        return ""

    lanes, used = {}, {}
    for i, (a, b, via) in enumerate(edges):
        sd = outer(a, b, via)
        if sd:
            lanes[i] = used.get(sd, 0)
            used[sd] = lanes[i] + 1
    segs = []
    for i, (a, b, via) in enumerate(edges):
        p, q = pos[a], pos[b]
        sd = outer(a, b, via)
        if sd:
            side = -1 if sd == "left" else 1
            if side < 0:
                g = max(6, min(p[0], q[0]) - R - 46 - lanes[i] * 8)
            else:
                g = min(W - 6, max(p[0], q[0]) + R + 46 + lanes[i] * 8)
            s0, c1, c2, s1 = (p[0] + side * (R + 3), p[1]), (g, p[1]), (g, q[1]), (q[0] + side * (R + 8), q[1])
            segs.append((a, b, [(s0, c1), (c1, c2), (c2, s1)]))
        elif p[0] == q[0]:
            segs.append((a, b, []))  # a short drop between neighbours in one column
        else:
            L = math.hypot(q[0] - p[0], q[1] - p[1])
            u = ((q[0] - p[0]) / L, (q[1] - p[1]) / L)
            segs.append((a, b, [((p[0] + u[0] * (R + 3), p[1] + u[1] * (R + 3)), (q[0] - u[0] * (R + 8), q[1] - u[1] * (R + 8)))]))
    return pos, segs


def flat(screens, edges, W):
    """Mirror flat() of the page: the horizontal tree of the layouts Top, Bottom and Tree only.

    Returns its size, the node centres, the side of each node that has its label, and each edge as a list of points.
    The rows go from left to right and the columns from top to bottom. The step between two rows fills the width, but
    never gets too small for the labels: a long path makes the tree wider than W.
    """
    row = {k: s.get("row") or 0 for k, s in screens.items()}
    col = {k: min(2, s.get("col") or 0) for k, s in screens.items()}
    half = {k: len(s.get("short") or s.get("name") or "") * CHAR / 2 for k, s in screens.items()}
    reach = {k: max(half[k] + 10, R + 22) for k in screens}  # a line around the tree starts this far beside the label
    rows, cols = max(row.values()), max(col.values())
    step = 60
    for c in range(cols + 1):
        line = sorted((k for k in screens if col[k] == c), key=row.get)
        for a, b in zip(line, line[1:]):
            if row[b] > row[a]:
                step = max(step, (reach[a] + reach[b] + 8) / (row[b] - row[a]))
    pad = max(40, max(half.values()) + 8)
    if rows:
        step = max(step, min(260, (W - 2 * pad) / rows))
    w = max(W, 2 * pad + rows * step)

    def around(a, b, via):
        """-1: the edge goes around the top of the tree, 1: around the bottom, 0: straight."""
        if via:
            return -1 if via == "left" else 1
        lo, hi = min(row[a], row[b]), max(row[a], row[b])
        if col[a] == col[b] and (row[b] < row[a] or any(col[k] == col[a] and lo < row[k] < hi for k in screens)):
            return -1 if cols and not col[a] else 1
        return 0

    sides = [around(*e) for e in edges]
    top = R + 34 + (4 + 8 * sides.count(-1) if -1 in sides else 0)
    low = top + cols * 95 + R + (26 if cols else 4)
    h = low + 8 + (4 + 8 * sides.count(1) if 1 in sides else 0)
    pos = {k: ((w - rows * step) / 2 + row[k] * step, top + col[k] * 95) for k in screens}
    straight = [(pos[a], pos[b]) for (a, b, _), sd in zip(edges, sides) if not sd]

    # Labels: above the first column, below the last one. In a middle column, on the side with the least in the way.
    spot = {k: "below" if col[k] else "above" for k in screens}
    for k in sorted((k for k in screens if 0 < col[k] < cols), key=row.get):
        def in_the_way(side):
            x0, y0, x1, y1 = label_box(pos[k], half[k], side, 4)
            n = 99 if x0 < 0 or x1 > w else 0  # a line across a label is better than a label that is cut off
            n += sum(seg_hits_box(p, q, (x0, y0, x1, y1)) for p, q in straight)
            for o in screens:
                if o != k:
                    (x, y), b = pos[o], label_box(pos[o], half[o], spot[o])
                    n += x0 - R < x < x1 + R and y0 - R < y < y1 + R
                    n += x0 < b[2] and b[0] < x1 and y0 < b[3] and b[1] < y1
            return n
        spot[k] = min(("below", "above", "right", "left"), key=in_the_way)

    pairs, used, lines = {(a, b) for a, b, _ in edges}, {-1: 0, 1: 0}, []
    for (a, b, _), v in zip(edges, sides):
        (px, py), (qx, qy) = pos[a], pos[b]
        if v:
            lane = top - R - 34 - 8 * used[v] if v < 0 else low + 10 + 8 * used[v]
            used[v] += 1
            d = 1 if qx >= px else -1

            def end(k, s, gap):
                x, y = pos[k]
                if spot[k] != ("above" if v < 0 else "below"):
                    return [(x, y + v * gap), (x, lane)]
                return [(x + s * gap, y + v * 10), (x + s * reach[k], y + v * 10), (x + s * reach[k], lane)]
            lines.append(end(a, d, R + 3) + end(b, -d, R + 8)[::-1])
        elif py == qy:
            lines.append([(px + R + 3, py), (qx - R - 8, qy)])
        else:
            L = math.hypot(qx - px, qy - py)
            ux, uy = (qx - px) / L, (qy - py) / L
            off = -4 if (b, a) in pairs else 0  # two opposite edges: two parallel lines
            lines.append([(px + ux * (R + 3) - uy * off, py + uy * (R + 3) + ux * off),
                          (qx - ux * (R + 8) - uy * off, qy - uy * (R + 8) + ux * off)])
    return w, h, pos, spot, lines


def label_box(centre, half, side, pad=0):
    """The box of a label on this side of its node: x0, y0, x1, y1."""
    x, y = centre
    x0, y0 = {"above": (x - half, y - R - 26), "below": (x - half, y + R + 7),
              "right": (x + R + 10, y - 10), "left": (x - R - 10 - 2 * half, y - 10)}[side]
    return x0 - pad, y0 - pad, x0 + 2 * half + pad, y0 + 19 + pad


def seg_point_dist(a, b, p):
    (x1, y1), (x2, y2), (px, py) = a, b, p
    dx, dy = x2 - x1, y2 - y1
    t = max(0, min(1, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy or 1)))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def seg_hits_box(a, b, box):
    x0, y0, x1, y1 = box
    for i in range(61):
        t = i / 60
        x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
        if x0 <= x <= x1 and y0 <= y <= y1:
            return True
    return False


def main(path):
    flow = load(path)
    errors, warnings, infos = [], [], []
    err, warn, info = errors.append, warnings.append, infos.append

    raw = json.dumps(flow)
    if "</script" in raw.lower():
        err("A text field contains '</script', which would end the data block early.")

    screens = flow.get("screens") or {}
    start = flow.get("start")
    if not screens:
        err("No screens.")
        return report(errors, warnings, flow)
    if start not in screens:
        err(f"start '{start}' is not a screen key.")

    base = os.path.dirname(os.path.abspath(path))
    on_disk = not path.lower().endswith(".json")
    img_bytes = 0

    def check_link(link, where):
        if not isinstance(link, dict) or not link.get("url"):
            err(f"{where}: a link needs a 'url' (and a 'label').")
            return
        if not link.get("label"):
            warn(f"{where}: link {link['url']} has no 'label'.")
        if not re.match(r"^https?://", link["url"], re.I):
            warn(f"{where}: link '{link.get('label')}' should be a full https:// address (mailto and app links fail in many viewers).")

    def check_images(images, where):
        nonlocal img_bytes
        for im in images:
            src = im.get("src") if isinstance(im, dict) else None
            if not src:
                err(f"{where}: an image has no 'src'.")
                continue
            short_src = src[:48] + ("…" if len(src) > 48 else "")
            if not im.get("alt"):
                warn(f"{where}: image {short_src} has no 'alt'; describe what the screen shows.")
            if src.startswith("data:"):
                if not src.startswith("data:image/"):
                    err(f"{where}: embedded image {short_src} is not a data:image URI.")
                elif len(src) > 2_800_000:
                    warn(f"{where}: an embedded image is over 2 MB; shrink it with prep_images.py.")
                img_bytes += len(src) * 3 // 4
            elif re.match(r"^(https?:)?//", src, re.I):
                warn(f"{where}: image {short_src} is on another site, and artifact pages block remote images. "
                     "Save the file next to the page, or move the URL to 'links'.")
            elif re.match(r"^[a-z][a-z0-9+.-]*:", src, re.I):
                err(f"{where}: image src {short_src} must be a relative file path or a data:image URI.")
            else:
                ext = os.path.splitext(src)[1].lower()
                if ext in (".heic", ".heif", ".avif", ".tif", ".tiff", ".bmp"):
                    err(f"{where}: {src} is a format pages can't share; convert it with prep_images.py.")
                elif ext not in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"):
                    warn(f"{where}: {src} has an unusual extension for an image.")
                if on_disk:
                    full = os.path.join(base, src)
                    if not os.path.isfile(full):
                        warn(f"{where}: image file {src} isn't next to the page. Publish it with the page, "
                             "unless the artifact already has it from an earlier version.")
                    else:
                        img_bytes += os.path.getsize(full)

    for link in flow.get("links") or []:
        check_link(link, "links")

    platforms = flow.get("platforms")
    if not platforms:
        warn("no 'platforms': ask which platforms the flow targets (ios, android, mac, web) and list them.")
    elif [p for p in platforms if p not in PLATFORMS]:
        err(f"platforms {[p for p in platforms if p not in PLATFORMS]} must be ios, android, mac or web.")
    plats = set(platforms or []) & PLATFORMS

    def check_notes(notes, where):
        for n in notes or []:
            if isinstance(n, dict):
                if not n.get("text"):
                    err(f"{where}: a note object needs 'text'.")
                for p in n.get("on") or []:
                    if p not in plats:
                        warn(f"{where}: a note is for '{p}', which isn't in platforms.")
            elif not isinstance(n, str):
                err(f"{where}: notes are text, or {{\"text\": …, \"on\": [platforms]}} objects.")

    def check_body(value, where):
        if len(json.dumps(value)) > 4000:
            warn(f"{where}: the example is long; keep the fields that matter so it stays readable.")
        scan(value, where)

    def scan(value, where, path=""):
        """Warn about values that look like real secrets or personal data."""
        if isinstance(value, dict):
            for key, v in value.items():
                p = f"{path}.{key}" if path else str(key)
                if (SECRET_KEY.match(str(key)) and isinstance(v, (str, int, float)) and not isinstance(v, bool)
                        and str(v).strip() and not placeholder(v)):
                    warn(f"{where}: {p} looks like a real secret or personal value; use a placeholder such as <{key}>.")
                    continue
                scan(v, where, p)
        elif isinstance(value, list):
            for i, v in enumerate(value):
                scan(v, where, f"{path}[{i}]")
        elif isinstance(value, str) and not placeholder(value):
            for rx, what in SECRET_VALUES:
                if rx.search(value):
                    warn(f"{where}: {path or 'the value'} contains what looks like {what}; use a placeholder.")
                    break
            for m in EMAIL.finditer(value):
                if not SAFE_EMAIL_DOMAIN.search(m.group(1)):
                    warn(f"{where}: {path or 'the value'} has a real-looking email ({m.group(0)}); use name@example.com.")
            digits = re.sub(r"[ -]", "", value)
            if digits.isdigit() and 13 <= len(digits) <= 19 and luhn(digits):
                warn(f"{where}: {path or 'the value'} looks like a card number; use a placeholder or the PSP's documented test card.")

    def check_req(api, req, where):
        if req is None:
            return
        if not api:
            warn(f"{where}: has 'req' but no 'api'.")
            return
        check_body(req, where)
        if not isinstance(req, dict):
            return
        extra = set(req) - REQ_KEYS
        if extra:
            warn(f"{where}: request keys {sorted(extra)} aren't shown; use path, query, headers and body.")
        holes = set(re.findall(r"\{(\w+)\}", api))
        given = set(req["path"]) if isinstance(req.get("path"), dict) else set()
        if holes - given:
            warn(f"{where}: {api} has path params {sorted(holes - given)} missing from req.path.")
        if given - holes:
            warn(f"{where}: req.path has {sorted(given - holes)}, which {api} doesn't use.")

    check_notes((flow.get("rules") or {}).get("a11y"), "rules.a11y")
    all_aids = {}

    ids, places, outs = {}, {}, {}
    for k, s in screens.items():
        where = f"screen '{k}'"
        check_images(s.get("images") or [], where)
        for link in s.get("links") or []:
            check_link(link, where)
        system = s.get("system") is True   # shown by the operating system: no IDs of ours
        if "system" in s and not isinstance(s["system"], bool):
            err(f"{where}: system must be true or false.")
        for field in ("id", "name") + (() if system else ("enter",)):
            if field not in s:
                err(f"{where}: missing '{field}'.")
        if s.get("id") in ids:
            err(f"{where}: id {s.get('id')} is also used by '{ids[s.get('id')]}'.")
        ids[s.get("id")] = k
        if s.get("kind", "main") not in KINDS:
            err(f"{where}: kind must be one of {sorted(KINDS)}.")
        col, row = s.get("col", 0), s.get("row", 0)
        if not isinstance(col, int) or not 0 <= col <= 2:
            err(f"{where}: col must be 0, 1 or 2.")
        if not isinstance(row, (int, float)) or row < 0:
            err(f"{where}: row must be a number of 0 or more.")
        if (col, row) in places:
            err(f"{where}: same col/row as '{places[(col, row)]}'.")
        places[(col, row)] = k
        if s.get("icon") not in ICONS:
            warn(f"{where}: icon '{s.get('icon')}' is not in the template, so a plain dot is drawn.")
        short = s.get("short") or s.get("name", "")
        if len(short) > 14:
            warn(f"{where}: short label '{short}' is long ({len(short)} chars); keep it to 14 or fewer so it fits under the node.")
        if not (s.get("enter") or {}).get("ev"):
            warn(f"{where}: no event on enter.")
        if not s.get("a11y") and not s.get("elements") and not system:
            warn(f"{where}: no accessibility elements or notes.")
        if not s.get("exits") and s.get("kind") != "goal":
            warn(f"{where}: no exits, so a walk stops here.")
        check_notes(s.get("a11y"), where)
        elements = s.get("elements") or []
        if plats and not s.get("aid") and not system:
            warn(f"{where}: no screen 'aid' (accessibility ID of the screen's root view).")
        if plats and not elements and not system:
            warn(f"{where}: no 'elements' with accessibility IDs.")
        if system and (s.get("aid") or elements):
            warn(f"{where}: it's a system screen, so the app can't set IDs on it; leave out 'aid' and 'elements'.")
        local = set()
        for e in elements:
            a = e.get("aid") if isinstance(e, dict) else None
            if not a:
                err(f"{where}: an element has no 'aid'.")
                continue
            if a in local:
                err(f"{where}: element ID '{a}' is listed twice.")
            local.add(a)
            if a in all_aids and all_aids[a] != k:
                warn(f"element ID '{a}' is on both '{all_aids[a]}' and '{k}'; give each screen its own IDs.")
            all_aids.setdefault(a, k)
            if re.search(r"\s", a):
                warn(f"{where}: element ID '{a}' has spaces; an ID should be one token.")
            if not e.get("name"):
                warn(f"{where}: element '{a}' has no 'name' (what it is).")
            if e.get("role") not in ROLES:
                warn(f"{where}: element '{a}' has role '{e.get('role')}'; use one of: {', '.join(sorted(ROLES))}.")
            if e.get("role") in INTERACTIVE and not e.get("label"):
                warn(f"{where}: element '{a}' has no 'label' (what screen readers announce).")
            for p in (e.get("ids") or {}):
                if p not in plats:
                    warn(f"{where}: element '{a}' has an ID for '{p}', which isn't in platforms.")
        enter = s.get("enter") or {}
        if enter.get("evBy") not in (None, "app", "server"):
            err(f"{where}: on enter, evBy must be \"app\" or \"server\".")
        for p in event_list_problems(enter):
            err(f"{where}: on enter, {p}.")
        if any(SERVER_IN_EV.search(ev) for ev, _ in events_of(enter)):
            warn(f"{where}: on enter, mark a server event with \"evBy\": \"server\" instead of writing it in 'ev'.")
        check_req(enter.get("api"), enter.get("req"), f"{where} on enter")
        if "res" in enter:
            if not enter.get("api"):
                warn(f"{where}: on enter has 'res' but no 'api'.")
            check_body(enter["res"], f"{where} on enter")
        for x in s.get("exits") or []:
            if not x.get("act"):
                err(f"{where}: an exit has no 'act'.")
            if x.get("el") and x["el"] not in local:
                err(f"{where}: exit '{x.get('act')}' points at element '{x['el']}', which isn't in this screen's elements.")
            first, _, rest = str(x.get("act", "")).partition(" ")
            if not x.get("el") and elements and rest and first in POINTED:
                warn(f"{where}: exit '{x.get('act')}' has no 'el'; link it to the element it's {POINTED[first]} on so test cases can find it.")
            if x.get("el") and first not in VERBS:
                warn(f"{where}: exit '{x.get('act')}' happens on an element but starts with '{first}'; start it with a verb "
                     "from the list in data-format.md (Tap, Click, Type, Select…) so test cases read well.")
            check_req(x.get("api"), x.get("req"), f"{where} exit '{x.get('act')}'")
            for o in x.get("out") or []:
                if o.get("evBy") not in (None, "app", "server"):
                    err(f"outcome '{o.get('id')}': evBy must be \"app\" or \"server\".")
                for p in event_list_problems(o):
                    err(f"outcome '{o.get('id')}': {p}.")
                if any(SERVER_IN_EV.search(ev) for ev, _ in events_of(o)):
                    warn(f"outcome '{o.get('id')}': mark a server event with \"evBy\": \"server\" instead of writing it in 'ev'.")
                if "res" in o:
                    if not x.get("api"):
                        warn(f"outcome '{o.get('id')}': has 'res' but its exit has no 'api'.")
                    check_body(o["res"], f"outcome '{o.get('id')}'")
            if not x.get("out"):
                err(f"{where}: exit '{x.get('act')}' has no outcomes.")
            for o in x.get("out") or []:
                oid = o.get("id")
                if not oid:
                    err(f"{where}: an outcome of '{x.get('act')}' has no id.")
                    continue
                if oid in outs:
                    err(f"outcome id '{oid}' is used twice.")
                outs[oid] = (k, x, o)
                if o.get("to") and o.get("end"):
                    err(f"outcome '{oid}': use 'to' or 'end', not both.")
                if o.get("to") and o["to"] not in screens:
                    err(f"outcome '{oid}': 'to' points to unknown screen '{o['to']}'.")
                if o.get("to") == k:
                    warn(f"outcome '{oid}': 'to' is its own screen; leave 'to' out for 'stays here'.")
                if x.get("api") and not o.get("code"):
                    warn(f"outcome '{oid}': its exit calls {x['api']} but it has no response code.")
                if o.get("code") and not x.get("api"):
                    warn(f"outcome '{oid}': has code {o['code']} but its exit has no 'api'.")

    # Ways in: deep links, push notifications, saved sessions…
    entries = flow.get("entries") or []
    entry_map = {}
    if not isinstance(entries, list):
        err("entries must be a list of ways in.")
        entries = []
    for i, e in enumerate(entries):
        if not isinstance(e, dict) or not e.get("id"):
            err(f"entries[{i}] needs an id.")
            continue
        where = f"way in '{e['id']}'"
        if e["id"] in entry_map:
            err(f"way in id '{e['id']}' is used twice.")
        entry_map[e["id"]] = e
        if e.get("to") not in screens:
            err(f"{where}: 'to' must be a screen key.")
        if not e.get("label"):
            warn(f"{where}: give it a short 'label'; buttons and the journey log show it.")
        if not e.get("kind"):
            warn(f"{where}: say what kind of way in it is, such as deep link, push notification or saved session.")
        first = str(e.get("act", "")).split(" ", 1)[0]
        if e.get("act") and first not in VERBS:
            warn(f"{where}: act '{e['act']}' starts with '{first}'; start it with a verb (Tap, Open, Reopen…) so test cases read well.")
        if e.get("evBy") not in (None, "app", "server"):
            err(f"{where}: evBy must be \"app\" or \"server\".")
        for p in event_list_problems(e):
            err(f"{where}: {p}.")
        for pl in e.get("on") or []:
            if pl not in plats:
                warn(f"{where}: is for '{pl}', which isn't in platforms.")
        if e.get("url"):
            scan({"url": e["url"]}, where)

    # Focus and announcements
    def check_focus(f, k, where):
        if f is None:
            return
        if not isinstance(f, str) or not f.strip():
            err(f"{where}: focus must be an element ID, or a few words.")
        elif LOOKS_LIKE_ID.match(f) and f not in {x.get("aid") for x in screens[k].get("elements") or []} | {screens[k].get("aid")}:
            warn(f"{where}: focus '{f}' isn't an element ID on {screens[k].get('id', k)}.")
    def check_announce(a, where):
        if a is not None and (not isinstance(a, str) or not a.strip()):
            err(f"{where}: announce must be the text the screen reader says.")
    silent = []
    for k, s_ in screens.items():
        en = s_.get("enter") or {}
        check_focus(en.get("focus"), k, f"screen '{k}' on enter")
        check_announce(en.get("announce"), f"screen '{k}' on enter")
    for oid, (k, x, o) in outs.items():
        if o.get("end") and o.get("focus"):
            warn(f"outcome '{oid}': it leaves the flow, so 'focus' has nowhere to go.")
        elif o.get("to") in screens or not o.get("to"):
            check_focus(o.get("focus"), o["to"] if o.get("to") in screens else k, f"outcome '{oid}'")
        check_announce(o.get("announce"), f"outcome '{oid}'")
        if FAIL_CODE.match(str(o.get("code") or "")) and not o.get("to") and not o.get("end") and not o.get("focus") and not o.get("announce"):
            silent.append(oid)
    if silent:
        one = len(silent) == 1
        info(f"{len(silent)} error outcome{'' if one else 's'} stay{'s' if one else ''} on the screen without focus or announce ({', '.join(silent)}); "
             "fine if rules.a11y covers them, but per-outcome lines tell testers what to expect")

    # Every call needs a failure outcome, unless a navigation rule covers network errors and 5xx for every call
    nav_rows = (flow.get("rules") or {}).get("nav") or []
    generic = any(isinstance(r, list) and r and GENERIC_FAIL.search(str(r[0])) for r in nav_rows)
    relied = []
    for k, s_ in screens.items():
        for x in s_.get("exits") or []:
            if x.get("api") and x.get("out") and not any(FAIL_CODE.match(str(o.get("code") or "")) for o in x["out"]):
                if generic:
                    relied.append(f"{s_.get('id', k)} {x.get('act')}")
                else:
                    warn(f"{s_.get('id', k)} exit '{x.get('act')}' calls {x['api']} but has no failure outcome (4xx, 5xx or Timeout). "
                         "Add what the user sees when it fails, or a rules.nav row for network errors and 5xx on any call.")
    if relied:
        one = len(relied) == 1
        info(f"{len(relied)} call{'' if one else 's'} {'has' if one else 'have'} no failure outcome of {'its' if one else 'their'} own and rel{'ies' if one else 'y'} on the navigation rule for errors: {'; '.join(relied)}")

    # Scope and security
    scope = flow.get("scope")
    if scope is not None:
        if not isinstance(scope, dict) or set(scope) - {"in", "out"}:
            err("scope must be {\"in\": [...], \"out\": [...]}.")
        else:
            for side in ("in", "out"):
                v = scope.get(side)
                if v is not None and (not isinstance(v, list) or not all(isinstance(t, str) and t.strip() for t in v)):
                    err(f"scope.{side} must be a list of short lines.")
    sec = flow.get("security")
    if sec is not None:
        if not isinstance(sec, list):
            err("security must be a list of notes.")
        else:
            check_notes(sec, "security")
            scan(sec, "security")

    # Reachability from start and the ways in
    seen = {start} | {e["to"] for e in entry_map.values() if e.get("to") in screens}
    todo = list(seen)
    while todo:
        k = todo.pop()
        for x in screens.get(k, {}).get("exits") or []:
            for o in x.get("out") or []:
                t = o.get("to")
                if t in screens and t not in seen:
                    seen.add(t)
                    todo.append(t)
    for k in screens:
        if k not in seen:
            warn(f"screen '{k}' can't be reached from start '{start}'{' or a way in' if entry_map else ''}.")

    # Edges
    edges = flow.get("edges") or []
    pairs = set()
    good_edges = []
    for e in edges:
        if not (isinstance(e, list) and len(e) in (3, 4)):
            err(f"edge {e} must be [from, to, kind] or [from, to, kind, \"left\"|\"right\"].")
            continue
        a, b, t = e[:3]
        via = e[3] if len(e) == 4 else None
        ok = True
        if a not in screens or b not in screens:
            err(f"edge {e} uses an unknown screen.")
            ok = False
        if t not in EDGE_KINDS:
            err(f"edge {e}: kind must be m (main), d (detour) or r (back to fix).")
        if via is not None and via not in ("left", "right"):
            err(f"edge {e}: the 4th item routes the line around the tree and must be \"left\" or \"right\".")
        if (a, b) in pairs:
            warn(f"edge {a}->{b} is listed twice.")
        pairs.add((a, b))
        if ok:
            good_edges.append((a, b, via))
    moves = {(k, o["to"]) for k, x, o in outs.values() if o.get("to") and o["to"] != k}
    back_moves = {(k, o["to"]) for k, x, o in outs.values() if o.get("to") and x.get("act") == "Back"}
    for a, b in sorted(moves - pairs - back_moves):
        warn(f"an outcome moves {a} -> {b} but no edge draws it (fine for rare moves; add [\"{a}\", \"{b}\", \"r\"] or \"d\" if it matters).")
    for a, b in sorted(pairs - moves):
        warn(f"edge {a}->{b} is drawn but no outcome takes it.")

    # Presets and initial state
    presets = flow.get("presets") or []
    for i, p in enumerate(presets):
        name = p.get("label", f"preset {i}")
        if not p.get("label") or not p.get("full"):
            warn(f"preset {i}: give it a short 'label' (chip) and a 'full' scenario name.")
        if p.get("entry") is not None and p["entry"] not in entry_map:
            err(f"preset '{name}': entry '{p['entry']}' isn't one of the ways in.")
        cur, ended = (entry_map[p["entry"]]["to"] if p.get("entry") in entry_map else start), False
        for n, sid in enumerate(p.get("steps") or [], 1):
            if ended:
                err(f"preset '{name}' step {n} ('{sid}') comes after the flow already ended.")
                break
            if sid not in outs:
                err(f"preset '{name}' step {n}: unknown outcome '{sid}'.")
                break
            k, x, o = outs[sid]
            if k != cur:
                err(f"preset '{name}' step {n}: '{sid}' belongs to '{k}', but the walk is on '{cur}'.")
                break
            if o.get("end"):
                ended = True
            elif o.get("to"):
                cur = o["to"]
    ini = flow.get("initial")
    if ini:
        pi = ini.get("preset")
        if not isinstance(pi, int) or not 0 <= pi < len(presets):
            err(f"initial.preset {pi} is not a preset index.")
        elif ini.get("steps") is not None and not 0 <= ini["steps"] <= len(presets[pi].get("steps") or []):
            err("initial.steps is longer than that preset.")

    # Preconditions: plain phrases; the page adds Given/And
    def check_given(g, where):
        if g is None:
            return
        items = [g] if isinstance(g, str) else g
        if not isinstance(items, list) or not all(isinstance(t, str) and t.strip() for t in items):
            err(f"{where}: 'given' must be a list of short phrases.")
            return
        for t in items:
            if GHERKIN_WORD.match(t.strip()):
                warn(f"{where}: given '{t}' starts with a Gherkin word; the page adds Given/And itself.")
            elif t.rstrip().endswith("."):
                warn(f"{where}: given '{t}' ends with a full stop; write it as a phrase, like 'the cart is empty'.")
    check_given(flow.get("given"), "given")
    for i, p in enumerate(presets):
        check_given(p.get("given"), f"preset '{p.get('label', i)}'")

    # Version, status and changelog
    ver = flow.get("version")
    if ver is None:
        warn("no 'version' yet: add version, status and updated (YYYY-MM-DD), plus a first 'changes' entry.")
    elif not isinstance(ver, str):
        warn(f"version {ver!r}: write it as a string, like \"1.3\", so 1.10 doesn't turn into 1.1.")
    if flow.get("status") is not None and not isinstance(flow.get("status"), str):
        err("status must be text, such as \"Draft\" or \"Approved\".")
    if flow.get("updated") is not None and not is_date(flow.get("updated")):
        err(f"updated {flow.get('updated')!r} must be a date written YYYY-MM-DD.")
    changes = flow.get("changes")
    if changes is not None:
        if not isinstance(changes, list):
            err("changes must be a list of {version, date, items}, newest first.")
        else:
            seen_v, last_date = set(), None
            for i, c in enumerate(changes):
                if not isinstance(c, dict) or not c.get("version") or not isinstance(c.get("items"), list) or not c["items"]:
                    err(f"changes[{i}] needs a version and a non-empty items list.")
                    continue
                if not all(isinstance(t, str) and t.strip() for t in c["items"]):
                    err(f"changes[{i}]: every item must be a line of text.")
                if c["version"] in seen_v:
                    warn(f"changes: version {c['version']} is listed twice.")
                seen_v.add(c["version"])
                if c.get("date") is not None:
                    if not is_date(c["date"]):
                        err(f"changes[{i}] date {c['date']!r} must be YYYY-MM-DD.")
                    else:
                        if last_date and c["date"] > last_date:
                            warn(f"changes[{i}] ({c['version']}) is newer than the entry above it; list the newest first.")
                        last_date = c["date"]
            if ver and changes and isinstance(changes[0], dict) and changes[0].get("version") != ver:
                warn(f"version is {ver} but the newest changes entry is {changes[0].get('version')}; add an entry for {ver}.")
            if flow.get("updated") and changes and isinstance(changes[0], dict) and is_date(changes[0].get("date")) and is_date(flow.get("updated")) and changes[0]["date"] > flow["updated"]:
                warn("the newest changes entry is dated after 'updated'.")
    elif ver is not None:
        warn("there's a version but no 'changes' list; add one entry per version, newest first.")

    # Events: one name, one set of properties
    events = {}
    for k, s_ in screens.items():
        for ev, _ in events_of(s_.get("enter") or {}):
            events.setdefault(ev, []).append(f"{k} on enter")
    for oid, (k, x, o) in outs.items():
        for ev, _ in events_of(o):
            events.setdefault(ev, []).append(oid)
    for eid, e in entry_map.items():
        for ev, _ in events_of(e):
            events.setdefault(ev, []).append(f"way in '{eid}'")
    shapes, optional = {}, {}
    for ev, where in events.items():
        parsed = parse_ev(ev)
        if not parsed:
            if not SERVER_IN_EV.search(ev):  # that case already has its own warning
                warn(f"event '{ev}' ({', '.join(where)}): write it as name {{prop, prop: value}} so the tracking plan can read it.")
            continue
        name, keys, opt = parsed
        shapes.setdefault(name, []).append((keys, where))
        optional.setdefault(name, set()).update(opt)
    for name, uses in shapes.items():
        variants = {}
        for keys, where in uses:
            variants.setdefault(keys - optional[name], []).extend(where)
        if len(variants) > 1:
            parts = "; ".join(f"{{{', '.join(sorted(keys)) or 'no properties'}}} at {', '.join(w)}" for keys, w in variants.items())
            warn(f"event '{name}' is written with different properties: {parts}. Use one set everywhere, "
                 f"mark a property that is only sometimes sent with ?, like {{reason, attempts_left?}}, or give the variants different names.")

    # How much the example paths cover (information, not a problem)
    walked, reached, used = set(), {start}, set()
    for p in presets:
        cur = entry_map[p["entry"]]["to"] if p.get("entry") in entry_map else start
        if p.get("entry") in entry_map:
            used.add(p["entry"])
            reached.add(cur)
        for sid in p.get("steps") or []:
            if sid not in outs:
                break
            walked.add(sid)
            o = outs[sid][2]
            if o.get("end"):
                break
            if o.get("to") in screens:
                cur = o["to"]
                reached.add(cur)
    if not presets:
        warn("no example paths (presets): add the happy path at least, so readers can play it and the exported test cases get realistic routes.")
    elif outs:
        missing = [oid for oid in outs if oid not in walked]
        ways = f" and {len(used)} of {len(entry_map)} ways in" if entry_map else ""
        info(f"example paths cover {len(walked)} of {len(outs)} outcomes{ways}" + (f"; the test export adds a scenario for each of the rest: {', '.join(missing)}" if missing else ""))
    landing = {e.get("to") for e in entry_map.values()}
    unreached = [k for k in screens if k in seen and k not in reached and k not in landing]
    if presets and unreached:
        info(f"no example path reaches {', '.join(unreached)}; exported scenarios for those screens take the shortest route, which can skip setup steps (add a path through them if those tests matter)")

    rules = flow.get("rules") or {}
    for row in rules.get("nav") or []:
        if not (isinstance(row, list) and len(row) == 2):
            err(f"rules.nav row {row} must be [situation, what happens].")

    if img_bytes > 8 * 1024 * 1024:
        warn(f"screen images add up to {img_bytes // (1024 * 1024)} MB; shrink them with prep_images.py so the page loads fast on phones.")

    # Layout: lines through other nodes or labels, labels overlapping or off the edge
    if errors:
        return report(errors, warnings, flow, infos)
    half = {k: len(s.get("short") or s.get("name", "")) * CHAR / 2 for k, s in screens.items()}
    drawings = []
    for W in WIDTHS:
        pos, segs = geometry(screens, good_edges, W)
        drawings.append((f"at {W}px", W, pos, dict.fromkeys(screens, "below"), segs))
    for W in FLAT_WIDTHS:
        w, _, pos, spot, lines = flat(screens, good_edges, W)
        segs = [(a, b, list(zip(pts, pts[1:]))) for (a, b, _), pts in zip(good_edges, lines)]
        drawings.append(("in the horizontal tree", w, pos, spot, segs))
    for where, W, pos, spot, segs in drawings:
        box = {k: label_box(pos[k], half[k], spot[k]) for k in screens}
        for k in screens:
            x0, _, x1, _ = box[k]
            if x0 < 4 or x1 > W - 4:
                warn(f"{where} the label of '{k}' runs past the edge of the tree; shorten 'short'.")
        ks = list(screens)
        for i, a in enumerate(ks):
            for b in ks[i + 1:]:
                A, B = box[a], box[b]
                if A[0] < B[2] and B[0] < A[2] and A[1] < B[3] and B[1] < A[3]:
                    warn(f"{where} the labels of '{a}' and '{b}' overlap; move one or shorten them.")
        for a, b, parts in segs:
            for s0, s1 in parts:
                for k in screens:
                    if k not in (a, b) and seg_point_dist(s0, s1, pos[k]) < R + 6:
                        warn(f"{where} the line {a}->{b} runs through the node '{k}'; move a node, add rows, or route the edge \"left\"/\"right\".")
                    if seg_hits_box(s0, s1, label_box(pos[k], half[k], spot[k], 4)):
                        crossing = f"{where} the line {a}->{b} crosses the label of '{k}'"
                        if where.startswith("at "):
                            warn(f"{crossing}; move a node, add rows, or route the edge \"left\"/\"right\".")
                        elif f"{crossing}." not in infos:  # one change cannot always correct the two trees, and the label has an outline: it stays readable
                            info(f"{crossing}.")

    return report(errors, warnings, flow, infos)


def report(errors, warnings, flow, infos=None):
    for e in errors:
        print("ERROR  ", e)
    for w in dict.fromkeys(warnings):
        print("warning", w)
    for i in infos or []:
        print("info   ", i)
    screens = flow.get("screens") or {}
    n_out = sum(len(x.get("out") or []) for s in screens.values() for x in s.get("exits") or [])
    ver = flow.get("version")
    head = f"Version {ver}{' (' + flow['status'] + ')' if isinstance(flow.get('status'), str) else ''}: " if ver else ""
    n_ways = len(flow.get("entries") or [])
    ways = f"{n_ways} way{'' if n_ways == 1 else 's'} in, " if n_ways else ""
    print(f"{head}{len(screens)} screens, {n_out} outcomes, {ways}{len(flow.get('edges') or [])} edges, "
          f"{len(flow.get('presets') or [])} presets: {len(errors)} errors, {len(dict.fromkeys(warnings))} warnings")
    return 1 if errors else 0


if __name__ == "__main__":
    if hasattr(signal, "SIGPIPE"):
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # quiet exit when piped into head
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path", help="the flow-tree page (.html) or a flow JSON file")
    sys.exit(main(ap.parse_args().path))
