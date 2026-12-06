#!/usr/bin/env python3
"""Compare two versions of a flow and say what changed, starting with what breaks.

    python3 diff_flow.py old.html new.html      # pages or bare flow JSON files, in any mix
    python3 diff_flow.py old.json new.json --entry   # print only the suggested changelog entry

Breaking changes come first. Those are changes that make existing UI tests, test
tags, example paths or analytics stop matching: removed or renamed accessibility
IDs, removed or renamed outcome ids, screen keys and ways in, removed events or
event properties. Then every other change, then a suggested entry for the flow's
`changes` list (next version, today's date, one line per change), as JSON.

Run it before handing over an update: old = the page as published, new = your
edited flow. Standard library only.
"""
import argparse
import datetime
import json
import re
import signal
import sys

BLOCK = re.compile(r'<script type="application/json" id="flow">(.*?)</script>', re.S)
EV = re.compile(r"^\s*([^\s{}]+)\s*(?:\{([^{}]*)\})?\s*$")


def load(path):
    text = open(path, encoding="utf-8").read()
    if path.lower().endswith(".json"):
        return json.loads(text)
    m = BLOCK.search(text)
    if not m:
        sys.exit(f"{path}: no flow JSON block found.")
    return json.loads(m.group(1))


def plain(s):
    return str(s or "").replace("`", "").strip()


def norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[“”\"']", "", plain(s)).lower())


def short(v, n=70):
    if v is None:
        return ""
    t = plain(v) if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


def parse_ev(ev):
    m = EV.match(ev or "")
    if not m:
        return (str(ev).strip(), set(), set())
    keys = [p.split(":", 1)[0].strip() for p in (m.group(2) or "").split(",") if p.strip()]
    return m.group(1), {k for k in keys if not k.endswith("?")}, {k[:-1] for k in keys if k.endswith("?")}


def events_of(obj):
    """The events of an 'enter', an outcome or a way in, as (ev, by) pairs, by being "app" or "server".
    'ev' is text, or a list of texts and {"ev": ..., "evBy": ...} objects. A text item has the sender of
    its object; an object item has its own evBy, else the sender of its object; the default is "app".
    Items that aren't valid are left out (check_flow.py reports them)."""
    ev, own = obj.get("ev"), obj.get("evBy")
    items = ev if isinstance(ev, list) else [ev] if isinstance(ev, str) else []
    pairs = []
    for item in items:
        if isinstance(item, str) and item:
            pairs.append((item, "server" if own == "server" else "app"))
        elif isinstance(item, dict) and isinstance(item.get("ev"), str) and item["ev"]:
            pairs.append((item["ev"], "server" if (item.get("evBy") or own) == "server" else "app"))
    return pairs


def show_events(obj):
    """The events of an object on one line, with "(server)" after each event that the server sends."""
    return "; ".join(ev + (" (server)" if by == "server" else "") for ev, by in events_of(obj)) or "(none)"


class Flow:
    def __init__(self, d):
        self.d = d
        self.screens = d.get("screens") or {}
        self.outs = {}      # outcome id -> (screen key, exit, outcome)
        self.exits = []     # (screen key, exit)
        for k, s in self.screens.items():
            for x in s.get("exits") or []:
                self.exits.append((k, x))
                for o in x.get("out") or []:
                    if o.get("id"):
                        self.outs[o["id"]] = (k, x, o)

    def label(self, k):
        s = self.screens.get(k) or {}
        return f"{s.get('id', k)} {s.get('name', '')}".strip()

    def elements(self, k):
        return {e.get("aid"): e for e in (self.screens.get(k) or {}).get("elements") or [] if e.get("aid")}

    def events(self):
        out = {}
        def add(obj, where):
            for ev, by in events_of(obj):
                name, req, opt = parse_ev(ev)
                e = out.setdefault(name, {"req": set(), "opt": set(), "by": set(), "where": []})
                e["req"] |= req
                e["opt"] |= opt
                e["by"].add(by)
                e["where"].append(where)
        for k, s in self.screens.items():
            add(s.get("enter") or {}, f"{s.get('id', k)} on enter")
        for oid, (k, x, o) in self.outs.items():
            add(o, oid)
        for e in self.d.get("entries") or []:
            if isinstance(e, dict):
                add(e, f"way in {e.get('id')}")
        for e in out.values():
            e["req"] -= e["opt"]
        return out

    def endpoints(self):
        """api -> {'codes': set, 'req': [examples], 'res': {code: example}}"""
        out = {}
        for k, s in self.screens.items():
            en = s.get("enter") or {}
            if en.get("api"):
                e = out.setdefault(en["api"], {"codes": set(), "req": [], "res": {}})
                e["codes"].add(str(en.get("code") or "200"))
                if en.get("req") is not None:
                    e["req"].append(en["req"])
                if en.get("res") is not None:
                    e["res"][str(en.get("code") or "200")] = en["res"]
        for k, x in self.exits:
            if not x.get("api"):
                continue
            e = out.setdefault(x["api"], {"codes": set(), "req": [], "res": {}})
            if x.get("req") is not None:
                e["req"].append(x["req"])
            for o in x.get("out") or []:
                if o.get("code"):
                    e["codes"].add(str(o["code"]))
                if o.get("res") is not None:
                    e["res"][str(o.get("code") or "")] = o["res"]
        return out


def a11y_change(x, y):
    """What changed in focus and announce, in words."""
    bits = []
    fa, fb, aa, ab = x.get("focus"), y.get("focus"), x.get("announce"), y.get("announce")
    if fa != fb:
        bits.append(f"focus → {fb}" if not fa else f"no focus move (was {fa})" if not fb else f"focus {fa} → {fb}")
    if aa != ab:
        bits.append(f"announces “{ab}”" if not aa else f"no announcement (was “{aa}”)" if not ab else f"announces “{ab}” (was “{aa}”)")
    return "; ".join(bits)


def next_version(v):
    m = re.match(r"^(.*?)(\d+)$", str(v or ""))
    return f"{m.group(1)}{int(m.group(2)) + 1}" if m else "1.0"


def diff(a, b):
    A, B = Flow(a), Flow(b)
    breaking, changes, items, id_renames = [], [], [], {}
    brk = lambda why, text: breaking.append(f"[{why}] {text}")

    class Items(list):
        """Changelog lines; the ones added right after a brk() call are marked breaking."""
        def append(self, text, hard=None):
            super().append((len(breaking) > self.mark if hard is None else hard, text))
            self.mark = len(breaking)
    items = Items()
    items.mark = 0

    # Screens: removed, added, renamed keys (same display id or name), changed fields
    gone = [k for k in A.screens if k not in B.screens]
    new = [k for k in B.screens if k not in A.screens]
    key_map = {k: k for k in A.screens if k in B.screens}
    for k in list(gone):
        sa = A.screens[k]
        match = next((n for n in new if (sa.get("id") and B.screens[n].get("id") == sa.get("id")) or norm(B.screens[n].get("name")) == norm(sa.get("name"))), None)
        if match:
            brk("example paths, links", f"screen key '{k}' renamed to '{match}' ({B.label(match)}).")
            items.append(f"Screen key `{k}` is now `{match}`.")
            key_map[k] = match
            gone.remove(k)
            new.remove(match)
    for k in gone:
        brk("UI tests, example paths", f"screen {A.label(k)} ('{k}') removed, with its IDs and {sum(len(x.get('out') or []) for x in A.screens[k].get('exits') or [])} outcomes.")
        items.append(f"Removed screen {A.label(k)}.")
    for k in new:
        changes.append(f"New screen {B.label(k)} ('{k}').")
        items.append(f"New screen {B.label(k)}.")

    layout, a11y_moves = [], []
    for ka, kb in key_map.items():
        sa, sb = A.screens[ka], B.screens[kb]
        name_a, name_b = A.label(ka), B.label(kb)
        if sa.get("id") != sb.get("id"):
            changes.append(f"Screen '{kb}': display id {sa.get('id')} → {sb.get('id')}.")
            items.append(f"{sa.get('id')} is now {sb.get('id')}.")
        if sa.get("name") != sb.get("name"):
            changes.append(f"{sb.get('id', kb)}: renamed “{sa.get('name')}” → “{sb.get('name')}”.")
            items.append(f"{sb.get('id', kb)} renamed to {sb.get('name')}.")
        if sa.get("aid") != sb.get("aid"):
            if sa.get("aid"):
                brk("UI tests", f"{name_b}: screen root ID {sa.get('aid')} → {sb.get('aid') or 'removed'}.")
            else:
                changes.append(f"{name_b}: screen root ID {sb.get('aid')} added.")
            items.append(f"{sb.get('id', kb)} root ID is now `{sb.get('aid')}`." if sb.get("aid") else f"{sb.get('id', kb)} root ID removed.")
        for f in ("col", "row", "kind"):
            if sa.get(f) != sb.get(f):
                layout.append(sb.get("id", kb))
                break
        for f in ("intro", "extra"):
            if sa.get(f) != sb.get(f):
                changes.append(f"{name_b}: {f} changed.")
                items.append(f"{sb.get('id', kb)}: {'description' if f == 'intro' else 'extra notes'} updated.")
        if (sa.get("a11y") or []) != (sb.get("a11y") or []):
            changes.append(f"{name_b}: accessibility notes changed.")
            items.append(f"{sb.get('id', kb)}: accessibility notes updated.")
        ia = [i.get("src") for i in sa.get("images") or []]
        ib = [i.get("src") for i in sb.get("images") or []]
        if ia != ib:
            changes.append(f"{name_b}: screenshots {len(ia)} → {len(ib)}" + (" (replaced)" if len(ia) == len(ib) else "") + ".")
            items.append(f"{sb.get('id', kb)}: screenshots updated.")
        if (sa.get("links") or []) != (sb.get("links") or []):
            changes.append(f"{name_b}: links changed.")
            items.append(f"{sb.get('id', kb)}: links updated.")
        ea, eb = sa.get("enter") or {}, sb.get("enter") or {}
        if events_of(ea) != events_of(eb):
            changes.append(f"{name_b} on enter: events {show_events(ea)} → {show_events(eb)}.")
        for f in ("api", "note", "warn", "code"):
            if ea.get(f) != eb.get(f):
                changes.append(f"{name_b} on enter: {f} {short(ea.get(f)) or '(none)'} → {short(eb.get(f)) or '(none)'}.")
                if f == "api":
                    items.append(f"{sb.get('id', kb)} now calls `{eb['api']}` when it opens." if eb.get("api") else f"{sb.get('id', kb)} no longer calls `{ea['api']}` when it opens.")
                else:
                    items.append(f"{sb.get('id', kb)}: updated what happens when it opens.")
        if (ea.get("focus"), ea.get("announce")) != (eb.get("focus"), eb.get("announce")):
            changes.append(f"{name_b} on enter: {a11y_change(ea, eb)}.")
            a11y_moves.append(sb.get("id", kb))
        if ea.get("req") != eb.get("req") or ea.get("res") != eb.get("res"):
            changes.append(f"{name_b} on enter: request/response example changed.")

        # Accessibility IDs: matched by aid, renames by element name on the same screen
        ela, elb = A.elements(ka), B.elements(kb)
        added = {aid: e for aid, e in elb.items() if aid not in ela}
        for aid, e in ela.items():
            if aid in elb:
                f = elb[aid]
                for pl in sorted(set((e.get("ids") or {})) | set((f.get("ids") or {}))):
                    old_id, new_id = (e.get("ids") or {}).get(pl), (f.get("ids") or {}).get(pl)
                    if old_id != new_id:
                        if old_id:
                            brk("UI tests", f"{name_b}: {pl} ID for {e.get('name') or aid} {old_id} → {new_id or aid}.")
                        else:
                            changes.append(f"{name_b}: {pl} ID {new_id} added for {aid}.")
                        items.append(f"{sb.get('id', kb)}: {pl} ID for {e.get('name') or aid} is now `{new_id or aid}`.")
                if e.get("label") != f.get("label"):
                    changes.append(f"{name_b}: label of {aid} “{plain(e.get('label'))}” → “{plain(f.get('label'))}”.")
                    items.append(f"{sb.get('id', kb)}: accessibility label of `{aid}` is now “{plain(f.get('label'))}”.")
                if e.get("role") != f.get("role"):
                    changes.append(f"{name_b}: role of {aid} {e.get('role')} → {f.get('role')}.")
                    items.append(f"{sb.get('id', kb)}: `{aid}` is now a {f.get('role')}.")
                continue
            twin = next((x for x, g in added.items() if norm(g.get("name")) and norm(g.get("name")) == norm(e.get("name"))), None)
            if twin:
                brk("UI tests", f"{name_b}: ID {aid} renamed to {twin} ({e.get('name')}).")
                id_renames[(kb, aid)] = twin
                items.append(f"{sb.get('id', kb)}: ID `{aid}` renamed to `{twin}`.")
                added.pop(twin)
            else:
                elsewhere = next((B.label(k2) for k2 in B.screens if aid in B.elements(k2)), None)
                if elsewhere:
                    changes.append(f"ID {aid} moved from {name_b} to {elsewhere}.")
                    items.append(f"`{aid}` moved to {elsewhere}.")
                else:
                    brk("UI tests", f"{name_b}: ID {aid} removed ({e.get('name')}).")
                    items.append(f"{sb.get('id', kb)}: removed `{aid}` ({e.get('name')}).")
        moved_in = {aid for k2 in A.screens for aid in A.elements(k2)}
        fresh = [aid for aid in added if aid not in moved_in]
        if fresh:
            changes.append(f"{name_b}: new IDs {', '.join(fresh)}.")
            items.append(f"{sb.get('id', kb)}: new elements " + ", ".join(f"{added[a].get('name') or a} (`{a}`)" for a in fresh) + ".")
    if layout:
        changes.append(f"Tree layout: moved {', '.join(layout)}.")

    # Outcomes: removed, renamed (same screen, same action and code), added, changed
    def sig(fl, oid):
        k, x, o = fl.outs[oid]
        return (k, norm(x.get("act")), str(o.get("code") or ""), norm(o.get("cond")))
    out_new = [oid for oid in B.outs if oid not in A.outs]
    renamed = {}
    for oid in A.outs:
        if oid in B.outs:
            continue
        k, act, code, cond = sig(A, oid)
        twin = next((n for n in out_new if sig(B, n) == (key_map.get(k, k), act, code, cond)), None)
        if not twin:
            twin = next((n for n in out_new if sig(B, n)[:3] == (key_map.get(k, k), act, code)), None)
        if twin:
            renamed[oid] = twin
            out_new.remove(twin)
            brk("example paths, test tags", f"outcome id '{oid}' renamed to '{twin}'.")
            items.append(f"Outcome `{oid}` is now `{twin}`.")
        elif k in key_map:
            _, x, o = A.outs[oid]
            brk("example paths, test tags", f"outcome '{oid}' removed ({A.label(k)}: {plain(x.get('act'))}{' → ' + str(o['code']) if o.get('code') else ''}).")
            items.append(f"{A.screens[k].get('id', k)}: removed the outcome {plain(x.get('act'))}{' → ' + str(o['code']) if o.get('code') else ''}.")
    by_screen = {}
    for oid in out_new:
        k, x, o = B.outs[oid]
        if k in new:
            continue
        by_screen.setdefault(k, []).append(f"{plain(x.get('act'))}{' → ' + str(o['code']) if o.get('code') else ''}{' [' + o['cond'] + ']' if o.get('cond') else ''} ('{oid}')")
    for k, lst in by_screen.items():
        changes.append(f"{B.label(k)}: new outcomes {'; '.join(lst)}.")
        items.append(f"{B.screens[k].get('id', k)}: new outcome{'s' if len(lst) > 1 else ''} " + "; ".join(re.sub(r" \('[^']*'\)$", "", t) for t in lst) + ".")
    texts = {"note": [], "save": [], "res": []}
    seen_exit = set()
    for oid, (k, x, o) in A.outs.items():
        nid = renamed.get(oid, oid)
        if nid not in B.outs:
            continue
        k2, x2, o2 = B.outs[nid]
        where = f"{B.screens[k2].get('id', k2)} {plain(x2.get('act'))}{' → ' + str(o2['code']) if o2.get('code') else ''}"
        if (o.get("to"), o.get("end")) != (o2.get("to"), o2.get("end")):
            was = o.get("end") or A.label(o.get("to")) if o.get("to") or o.get("end") else "stays"
            now = o2.get("end") or B.label(o2.get("to")) if o2.get("to") or o2.get("end") else "stays"
            changes.append(f"{where} ('{nid}'): now goes to {now} (was {was}).")
            items.append(f"{where}: now goes to {now} (was {was}).")
        if events_of(o) != events_of(o2):
            changes.append(f"{where} ('{nid}'): events {show_events(o)} → {show_events(o2)}.")
        for f in ("code", "cond"):
            if o.get(f) != o2.get(f):
                changes.append(f"{where} ('{nid}'): {f} {short(o.get(f)) or '(none)'} → {short(o2.get(f)) or '(none)'}.")
                items.append(f"{where}: {f} is now {short(o2.get(f)) or 'removed'}.")
        for f in texts:
            if o.get(f) != o2.get(f):
                texts[f].append(nid)
        if (o.get("focus"), o.get("announce")) != (o2.get("focus"), o2.get("announce")):
            changes.append(f"{where} ('{nid}'): {a11y_change(o, o2)}.")
            a11y_moves.append(nid)
        if id(x) not in seen_exit:
            seen_exit.add(id(x))
            for f in ("act", "el", "cond", "api", "apinote"):
                if f == "el" and x.get("el") and id_renames.get((k2, x["el"])) == x2.get("el"):
                    continue
                if x.get(f) != x2.get(f):
                    changes.append(f"{B.label(k2)} exit “{plain(x.get('act'))}”: {f} {short(x.get(f)) or '(none)'} → {short(x2.get(f)) or '(none)'}.")
                    items.append(f"{B.screens[k2].get('id', k2)}: “{plain(x.get('act'))}” {'is now “' + plain(x2.get('act')) + '”' if f == 'act' else f'{f} is now ' + (short(x2.get(f)) or 'removed')}.")
            if x.get("req") != x2.get("req"):
                texts.setdefault("req", []).append(plain(x2.get("api")) or nid)
    if a11y_moves:
        items.append(f"Focus and announcements for {', '.join(a11y_moves[:8])}{' and more' if len(a11y_moves) > 8 else ''}.")
    if texts["note"]:
        changes.append(f"Notes changed on {', '.join(texts['note'])}.")
        items.append(f"Updated notes on {', '.join(texts['note'])}.")
    if texts["save"]:
        changes.append(f"What gets saved changed on {', '.join(texts['save'])}.")
        items.append(f"Updated what gets saved on {', '.join(texts['save'])}.")
    if texts["res"] or texts.get("req"):
        what = sorted(set(texts.get("req", []))) + texts["res"]
        changes.append(f"Request/response examples changed: {', '.join(what)}.")
        items.append("Updated request and response examples.")

    # Events
    eva, evb = A.events(), B.events()
    for name in eva:
        if name not in evb:
            brk("analytics", f"event {name} no longer fires anywhere (was at {', '.join(eva[name]['where'])}).")
            items.append(f"Removed event `{name}`.")
            continue
        ra, rb = eva[name]["req"] | eva[name]["opt"], evb[name]["req"] | evb[name]["opt"]
        lost, got = sorted(ra - rb), sorted(rb - ra)
        if lost:
            brk("analytics", f"event {name} lost properties: {', '.join(lost)}.")
        if lost or got:
            changes.append(f"Event {name}: " + "; ".join(p for p in [f"added {', '.join(got)}" if got else "", f"removed {', '.join(lost)}" if lost else ""] if p) + ".")
            items.append(f"Event `{name}`: " + "; ".join(p for p in [f"new properties {', '.join(got)}" if got else "", f"dropped {', '.join(lost)}" if lost else ""] if p) + ".")
        if eva[name]["by"] != evb[name]["by"]:
            changes.append(f"Event {name}: sent by {' and '.join(sorted(eva[name]['by']))} → {' and '.join(sorted(evb[name]['by']))}.")
            items.append(f"Event `{name}` is now sent by the {' and '.join(sorted(evb[name]['by']))}.")
    fresh_ev = [name for name in evb if name not in eva]
    for name in fresh_ev:
        changes.append(f"New event {name} ({', '.join(evb[name]['where'])}).")
    if fresh_ev:
        items.append(f"New event{'s' if len(fresh_ev) > 1 else ''} " + ", ".join(f"`{n}`" for n in fresh_ev) + ".")

    # Endpoints and response codes
    epa, epb = A.endpoints(), B.endpoints()
    for api in epa:
        if api not in epb:
            changes.append(f"Endpoint {api} is no longer called.")
            items.append(f"`{api}` is no longer called.")
        else:
            lost, got = sorted(epa[api]["codes"] - epb[api]["codes"]), sorted(epb[api]["codes"] - epa[api]["codes"])
            if got:
                changes.append(f"{api}: now handles {', '.join(got)}.")
                items.append(f"`{api}` now handles {', '.join(got)}.")
            if lost:
                changes.append(f"{api}: no longer handles {', '.join(lost)}.")
                items.append(f"`{api}` no longer handles {', '.join(lost)}.")
    for api in epb:
        if api not in epa:
            changes.append(f"New endpoint {api} (handles {', '.join(sorted(epb[api]['codes'])) or 'no codes listed'}).")
            items.append(f"New endpoint `{api}`.")

    # Ways in
    wa = {e.get("id"): e for e in a.get("entries") or [] if isinstance(e, dict)}
    wb = {e.get("id"): e for e in b.get("entries") or [] if isinstance(e, dict)}
    for wid, e in wa.items():
        if wid not in wb:
            brk("example paths, test tags", f"way in '{wid}' ({e.get('label')}) removed.")
            items.append(f"Removed the way in “{e.get('label') or wid}”.")
            continue
        f2 = wb[wid]
        moved = [f for f in ("to", "url", "cond", "kind", "label", "act", "note", "on") if e.get(f) != f2.get(f)]
        if events_of(e) != events_of(f2):
            moved.append("events")
        if moved:
            changes.append(f"Way in '{wid}': {', '.join(moved)} changed.")
            items.append(f"Way in “{f2.get('label') or wid}”: " + ("now opens " + B.label(f2.get("to")) if "to" in moved else "updated") + ".")
    added_ways = [wid for wid in wb if wid not in wa]
    if added_ways:
        changes.append(f"New ways in: {', '.join(added_ways)}.")
        items.append("New ways in: " + ", ".join(f"{wb[w].get('label') or w} ({wb[w].get('kind') or 'way in'})" for w in added_ways) + ".")
    if a.get("scope") != b.get("scope"):
        changes.append("Scope changed.")
        items.append("Added the scope." if not a.get("scope") else "Updated the scope.")
    if a.get("security") != b.get("security"):
        changes.append("Security and privacy rules changed.")
        items.append("Added security and privacy rules." if not a.get("security") else "Updated the security and privacy rules.")

    # Edges, example paths, top level
    ea = {tuple(e[:2]) for e in a.get("edges") or []}
    eb = {tuple(e[:2]) for e in b.get("edges") or []}
    if ea != eb:
        changes.append("Lines on the tree: " + "; ".join(p for p in [
            f"added {', '.join(f'{x}→{y}' for x, y in sorted(eb - ea))}" if eb - ea else "",
            f"removed {', '.join(f'{x}→{y}' for x, y in sorted(ea - eb))}" if ea - eb else ""] if p) + ".")
    pa = {p.get("label"): p for p in a.get("presets") or []}
    pb = {p.get("label"): p for p in b.get("presets") or []}
    grouped = {}
    for lab in pa:
        if lab not in pb:
            changes.append(f"Example path “{lab}” removed.")
            items.append(f"Removed the example path “{lab}”.")
            continue
        for f, what in (("steps", "steps"), ("full", "name"), ("given", "preconditions"), ("entry", "way in")):
            if pa[lab].get(f) != pb[lab].get(f):
                how = "added" if f == "given" and not pa[lab].get(f) else "removed" if f == "given" and not pb[lab].get(f) else "changed"
                changes.append(f"Example path “{lab}”: {what} {how}.")
                grouped.setdefault((what, how), []).append(f"“{lab}”")
    for (what, how), labs in grouped.items():
        names = labs[0] if len(labs) == 1 else ", ".join(labs[:-1]) + " and " + labs[-1]
        verb = {"added": "Added", "removed": "Removed", "changed": "Updated"}[how]
        items.append(f"{verb} the {what} {'to' if how == 'added' else 'from' if how == 'removed' else 'of'} the example path{'s' if len(labs) > 1 else ''} {names}.")
    for lab in pb:
        if lab not in pa:
            n_steps = len(pb[lab].get("steps") or [])
            changes.append(f"New example path “{lab}” ({n_steps} step{'' if n_steps == 1 else 's'}{', from the way in ' + pb[lab]['entry'] if pb[lab].get('entry') else ''}).")
            items.append(f"New example path “{pb[lab].get('full') or lab}”.")
    pla, plb = a.get("platforms") or [], b.get("platforms") or []
    if pla != plb:
        changes.append(f"Platforms {', '.join(pla) or 'none'} → {', '.join(plb) or 'none'}.")
        items.append(f"Platforms are now {', '.join(plb) or 'none'}.")
    if a.get("given") != b.get("given"):
        listed = "; ".join(b.get("given") if isinstance(b.get("given"), list) else [b.get("given") or ""])
        if not a.get("given"):
            changes.append(f"Preconditions for every scenario added: {listed}.")
            items.append(f"Every test scenario starts from: {listed}.")
        else:
            changes.append(f"Preconditions for every scenario changed to: {listed or '(none)'}.")
            items.append(f"Every test scenario now starts from: {listed}." if listed else "Removed the shared test preconditions.")
    ra, rb = a.get("rules") or {}, b.get("rules") or {}
    for f, label in (("nav", "navigation and error rules"), ("a11y", "accessibility rules"), ("ids", "ID convention"), ("analytics", "analytics rules")):
        if ra.get(f) != rb.get(f):
            changes.append(f"{label[0].upper() + label[1:]} changed.")
            items.append(f"Updated the {label}.")
    oa, ob = a.get("open") or [], b.get("open") or []
    closed, opened = [q for q in oa if q not in ob], [q for q in ob if q not in oa]
    if closed:
        changes.append(f"Open questions closed or reworded: {len(closed)}.")
        items.append(f"Closed {len(closed)} open question{'s' if len(closed) > 1 else ''}.")
    if opened:
        changes.append(f"New open questions: {len(opened)}.")
        items.append(f"Added {len(opened)} open question{'s' if len(opened) > 1 else ''}.")
    if (a.get("links") or []) != (b.get("links") or []):
        changes.append("Reference links changed.")
        items.append("Updated the reference links.")
    ordered = [t for hard, t in items if hard] + [t for hard, t in items if not hard]
    hard = {t for h, t in items if h}
    return breaking, changes, list(dict.fromkeys(("Breaking: " + t[0].lower() + t[1:]) if t in hard and not t[1:2].isupper() else ("Breaking: " + t) if t in hard else t for t in ordered))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("old", help="the flow as it was (published page or JSON)")
    ap.add_argument("new", help="the edited flow (page or JSON)")
    ap.add_argument("--entry", action="store_true", help="print only the suggested changelog entry, as JSON")
    a = ap.parse_args()
    old, new = load(a.old), load(a.new)
    breaking, changes, items = diff(old, new)
    va, vb = old.get("version"), new.get("version")
    version = vb if vb and vb != va else next_version(va or vb)
    entry = {"version": version, "date": datetime.date.today().isoformat(), "items": items or ["No content changes."]}
    if a.entry:
        print(json.dumps(entry, indent=2, ensure_ascii=False))
        return 0
    print(f"Old: version {va or '(none)'}{', ' + old['status'] if old.get('status') else ''}    New: version {vb or '(none)'}{', ' + new['status'] if new.get('status') else ''}")
    if breaking:
        print(f"\nBREAKING ({len(breaking)}): update the UI tests, test tags, example paths or dashboards that use these, or keep the old names.")
        for t in breaking:
            print("  ! " + t)
    if changes:
        print(f"\nOther changes ({len(changes)}):")
        for t in changes:
            print("  - " + t)
    if not breaking and not changes:
        print("\nNo differences in the flow data.")
        return 0
    if vb and vb == va:
        print(f"\nThe version is still {vb}: bump it, set 'updated' and add the entry below.")
    elif vb and (new.get("changes") or [{}])[0].get("version") == vb:
        print(f"\nThe new flow already has a changes entry for {vb}; compare it with the suggestion below.")
    if breaking and not (vb and vb != va):
        print("There are breaking changes; a bigger version step (such as the next major) may suit.")
    print("\nSuggested changes entry (newest first, so put it at the top of 'changes'):")
    print(json.dumps(entry, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    if hasattr(signal, "SIGPIPE"):
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # quiet exit when piped into head
    sys.exit(main())
