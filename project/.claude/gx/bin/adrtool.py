#!/usr/bin/env python3
"""adrtool: architecture decision records an agent can search and a machine can check.

One decision per file: docs/adr/NNNN-<slug>.md, with frontmatter (id, status, modules, tags,
dependencies, supersedes, enforced-by). Accepted ADRs are immutable; a change is a new ADR that
supersedes the old one.

  adrtool.py new "<title>" [--modules a,b] [--tags x,y] [--deps pkg,pkg] [--enforced-by path] [--accept]
  adrtool.py index                          regenerate docs/adr/INDEX.md (generated; never hand-edit)
  adrtool.py find <term>... [--module m] [--all]   active ADRs that match: read these before deciding
  adrtool.py accept ADR-0007                proposed -> accepted
  adrtool.py supersede ADR-OLD ADR-NEW      the only way to change an accepted decision
  adrtool.py link ADR-0007 <test path>      point an ADR at the test that enforces it (allowed on accepted ADRs)
  adrtool.py check                          frontmatter, links, enforced-by files, immutability

Options: --root <repo>  --base <git ref> (check: compare immutability against this ref; CI passes the PR base). Python 3.9+, standard library only.
"""
import argparse
import datetime as dt
import os
import re
import subprocess
import sys

ADR_DIR = "docs/adr"
STATUSES = ("proposed", "accepted", "superseded", "rejected")
LIST_KEYS = ("modules", "tags", "dependencies", "supersedes")
REQUIRED = ("id", "title", "status", "date")
FILE_RX = re.compile(r"^(\d{3,4})-.+\.md$")
ID_RX = re.compile(r"^ADR-(\d{4})$")
IMMUTABLE_KEYS = ("title", "date", "modules", "tags", "dependencies", "supersedes")

FALLBACK_TEMPLATE = """---
id: ADR-0000
title: <decision in one line>
status: proposed   # proposed | accepted | superseded | rejected
date: YYYY-MM-DD
modules: []
tags: []
dependencies: []   # packages or services this decision introduces
supersedes: []
superseded-by:
enforced-by: none  # path to the test or check that fails when this is violated, or "none"
---
## Context
Why this came up. What forced a choice.

## Decision
What we chose, in one or two sentences.

## Alternatives rejected
- Option: why not.

## Consequences
What we gave up. What must now be true. If enforced-by is "none", say why a machine cannot check this.

## How the agent applies it
One or two lines: the concrete do and don't a coding agent follows. This is what the router shows.
"""


def sh(args, cwd):
    try:
        return subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=20).stdout
    except Exception:
        return ""


def repo_root(start):
    out = sh(["git", "rev-parse", "--show-toplevel"], start).strip()
    return out or os.path.abspath(start)


# --------------------------------------------------------------------------- parsing

def _value(raw):
    raw = re.sub(r"\s+#.*$", "", raw).strip()
    if raw.startswith("[") and raw.endswith("]"):
        inner = raw[1:-1].strip()
        return [x.strip().strip("'\"") for x in inner.split(",") if x.strip()] if inner else []
    return raw.strip("'\"")


def split_front(text):
    if not text.startswith("---"):
        return None, text
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", text, re.S)
    if not m:
        return None, text
    return m.group(1), m.group(2)


def parse_text(text):
    front, body = split_front(text)
    meta = {}
    if front is not None:
        for line in front.splitlines():
            m = re.match(r"^([A-Za-z][\w-]*):\s*(.*)$", line)
            if m:
                meta[m.group(1)] = _value(m.group(2))
    for k in LIST_KEYS:
        v = meta.get(k, [])
        meta[k] = v if isinstance(v, list) else ([v] if v else [])
    meta["_has_front"] = front is not None
    meta["_body"] = body
    return meta


def adr_files(root):
    d = os.path.join(root, ADR_DIR)
    out = []
    try:
        names = sorted(os.listdir(d))
    except Exception:
        return out
    for n in names:
        m = FILE_RX.match(n)
        if m and int(m.group(1)) > 0:
            out.append(os.path.join(ADR_DIR, n).replace(os.sep, "/"))
    return out


def load_adrs(root):
    res = []
    for rel in adr_files(root):
        try:
            with open(os.path.join(root, rel), encoding="utf-8") as f:
                text = f.read()
        except Exception:
            continue
        meta = parse_text(text)
        meta["_path"] = rel
        meta["_num"] = int(FILE_RX.match(os.path.basename(rel)).group(1))
        res.append(meta)
    return res


def active(adrs):
    return [a for a in adrs if a.get("status") in ("accepted", "proposed")]


def applies_line(a):
    m = re.search(r"##\s*How the agent applies it\s*\n(.*?)(?:\n##|\Z)", a["_body"], re.S | re.I)
    if not m:
        return ""
    for ln in m.group(1).splitlines():
        if ln.strip():
            return ln.strip()
    return ""


# ------------------------------------------------------------------------ rendering

def render_index(adrs):
    def row(a):
        enf = a.get("enforced-by") or "none"
        return "| {id} | [{t}]({p}) | {s} | {m} | {tg} | {e} |".format(
            id=a.get("id", "?"), t=a.get("title", "?").replace("|", "/"),
            p=os.path.basename(a["_path"]), s=a.get("status", "?"),
            m=", ".join(a["modules"]) or "-", tg=", ".join(a["tags"]) or "-", e=enf)
    head = "| ID | Decision | Status | Modules | Tags | Enforced by |\n| --- | --- | --- | --- | --- | --- |"
    act = [a for a in adrs if a.get("status") in ("accepted", "proposed")]
    old = [a for a in adrs if a.get("status") not in ("accepted", "proposed")]
    out = ["# Architecture decisions", "",
           "_Generated by `python3 .claude/gx/bin/adrtool.py index`. Do not edit by hand._",
           "_Before reopening a question, run `adrtool.py find <topic>`. Change an accepted decision only with a new ADR that supersedes it._",
           "", "## Active", "", head] + [row(a) for a in act]
    if not act:
        out.append("| - | none yet | - | - | - | - |")
    if old:
        out += ["", "## Superseded or rejected", "", head] + [row(a) for a in old]
    return "\n".join(out) + "\n"


def write_index(root):
    path = os.path.join(root, ADR_DIR, "INDEX.md")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(render_index(load_adrs(root)))
    return path


# --------------------------------------------------------------------------- editing

def set_field(path, key, value):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    front, body = split_front(text)
    if front is None:
        raise ValueError("no frontmatter in " + path)
    lines, found = front.splitlines(), False
    for i, ln in enumerate(lines):
        m = re.match(r"^([A-Za-z][\w-]*):(.*)$", ln)
        if m and m.group(1) == key:
            comment = re.search(r"(\s+#.*)$", m.group(2))
            lines[i] = "%s: %s%s" % (key, value, comment.group(1) if comment and not value.startswith("[") else "")
            found = True
            break
    if not found:
        lines.append("%s: %s" % (key, value))
    with open(path, "w", encoding="utf-8") as f:
        f.write("---\n" + "\n".join(lines) + "\n---\n" + body)


def fmt_list(items):
    return "[" + ", ".join(items) + "]"


def slugify(title):
    s = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return (s[:60].rstrip("-")) or "decision"


def find_adr(root, ident):
    ident = ident.upper() if ident.upper().startswith("ADR-") else "ADR-%04d" % int(ident)
    for a in load_adrs(root):
        if a.get("id") == ident:
            return a
    return None


def cmd_new(root, a):
    adrs = load_adrs(root)
    num = max([x["_num"] for x in adrs] + [0]) + 1
    tpl_path = os.path.join(root, ".claude", "gx", "templates", "adr", "0000-template.md")
    try:
        with open(tpl_path, encoding="utf-8") as f:
            text = f.read()
    except Exception:
        text = FALLBACK_TEMPLATE
    ident = "ADR-%04d" % num
    path = os.path.join(root, ADR_DIR, "%04d-%s.md" % (num, slugify(a.title)))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    set_field(path, "id", ident)
    set_field(path, "title", a.title)
    set_field(path, "date", dt.date.today().isoformat())
    set_field(path, "status", "accepted" if a.accept else "proposed")
    for key, raw in (("modules", a.modules), ("tags", a.tags), ("dependencies", a.deps)):
        if raw:
            set_field(path, key, fmt_list([x.strip() for x in raw.split(",") if x.strip()]))
    if a.enforced_by:
        set_field(path, "enforced-by", a.enforced_by)
    write_index(root)
    rel = os.path.relpath(path, root)
    print("Created %s (%s). Fill Context, Decision, Alternatives, Consequences and 'How the agent applies it'." % (rel, ident))
    print("Link the enforcing test with `enforced-by:` when a machine can check it (skill gx-adr). Index regenerated.")
    return 0


def cmd_accept(root, ident):
    a = find_adr(root, ident)
    if not a:
        print("No such ADR: " + ident)
        return 2
    if a["status"] == "accepted":
        print(ident + " is already accepted.")
        return 0
    if a["status"] != "proposed":
        print("%s is %s; only a proposed ADR can be accepted." % (ident, a["status"]))
        return 2
    p = os.path.join(root, a["_path"])
    set_field(p, "status", "accepted")
    set_field(p, "date", dt.date.today().isoformat())
    write_index(root)
    print("Accepted %s. From now on it is immutable; change it only by superseding." % a["id"])
    return 0


def cmd_supersede(root, old_id, new_id):
    old, new = find_adr(root, old_id), find_adr(root, new_id)
    if not old or not new:
        print("Both ADRs must exist.")
        return 2
    if old["status"] != "accepted":
        print("%s is %s; only an accepted ADR needs superseding." % (old["id"], old["status"]))
        return 2
    set_field(os.path.join(root, old["_path"]), "status", "superseded")
    set_field(os.path.join(root, old["_path"]), "superseded-by", new["id"])
    sup = list(new["supersedes"])
    if old["id"] not in sup:
        sup.append(old["id"])
    set_field(os.path.join(root, new["_path"]), "supersedes", fmt_list(sup))
    write_index(root)
    print("%s superseded by %s. Accept %s if it is still proposed." % (old["id"], new["id"], new["id"]))
    return 0


def cmd_link(root, ident, path):
    a = find_adr(root, ident)
    if not a:
        print("No such ADR: " + ident)
        return 2
    if not os.path.exists(os.path.join(root, path)):
        print("%s does not exist. Write the test first." % path)
        return 2
    set_field(os.path.join(root, a["_path"]), "enforced-by", path)
    write_index(root)
    print("%s is now enforced by %s." % (a["id"], path))
    return 0


def words(s):
    return set(re.findall(r"[a-z0-9]{3,}", s.lower()))


def search(root, terms, module=None, include_old=False):
    adrs = load_adrs(root)
    pool = adrs if include_old else active(adrs)
    out = []
    tl = [t.lower() for t in terms if len(t) >= 3]
    for a in pool:
        if module and not any(module == m or module.startswith(m + "/") or m.startswith(module + "/") for m in a["modules"]):
            continue
        hay_strong = " ".join([a.get("title", "")] + a["tags"] + a["modules"] + a["dependencies"]).lower()
        hay_body = a["_body"].lower()
        score = sum(3 for t in tl if t in hay_strong) + sum(1 for t in tl if t in hay_body)
        if score or (module and not tl):
            out.append((score, a))
    out.sort(key=lambda x: (-x[0], x[1]["_num"]))
    return [a for _, a in out]


def cmd_find(root, terms, module, include_old):
    hits = search(root, terms, module, include_old)
    if not hits:
        print("No matching ADR. If you are about to make a lasting choice, record one: adrtool.py new \"<title>\" --modules ... --tags ...")
        return 0
    for a in hits[:10]:
        print("%s [%s] %s  (%s)" % (a["id"], a["status"], a.get("title", "?"), a["_path"]))
        ap = applies_line(a)
        if ap:
            print("    apply: " + ap)
        enf = a.get("enforced-by")
        if enf and enf != "none":
            print("    enforced by: " + enf)
    return 0


# ---------------------------------------------------------------------------- checks

def committed_text(root, rel, base="HEAD"):
    out = subprocess.run(["git", "show", "%s:%s" % (base, rel)], cwd=root, capture_output=True, text=True)
    return out.stdout if out.returncode == 0 else None


def check(root, base="HEAD"):
    """Return a list of (severity, message). severity is 'error' or 'warn'. base: git ref the immutability check compares to."""
    res = []
    adrs = load_adrs(root)
    seen = {}
    unenforced = 0
    for a in adrs:
        p = a["_path"]
        if not a["_has_front"]:
            res.append(("error", "%s has no frontmatter. Copy .claude/gx/templates/adr/0000-template.md." % p))
            continue
        for k in REQUIRED:
            if not a.get(k):
                res.append(("error", "%s: missing '%s'." % (p, k)))
        ident = a.get("id", "")
        m = ID_RX.match(ident)
        if not m:
            res.append(("error", "%s: id '%s' must look like ADR-0007." % (p, ident)))
        elif int(m.group(1)) != a["_num"]:
            res.append(("error", "%s: id %s does not match the file number." % (p, ident)))
        if ident in seen:
            res.append(("error", "%s: duplicate id %s (also %s)." % (p, ident, seen[ident])))
        seen[ident] = p
        st = a.get("status", "")
        if st and st not in STATUSES:
            res.append(("error", "%s: status '%s' must be one of %s." % (p, st, ", ".join(STATUSES))))
        if a.get("date") and not re.match(r"^\d{4}-\d{2}-\d{2}$", a["date"]):
            res.append(("error", "%s: date must be YYYY-MM-DD." % p))
        if st == "superseded" and not a.get("superseded-by"):
            res.append(("error", "%s: superseded but 'superseded-by' is empty." % p))
        if st == "accepted":
            enf = a.get("enforced-by", "")
            if not enf:
                res.append(("error", "%s: accepted ADR needs 'enforced-by' (a test or check path, or 'none')." % p))
            elif enf == "none":
                unenforced += 1
            elif not os.path.exists(os.path.join(root, enf)):
                res.append(("error", "%s: enforced-by '%s' does not exist. Write the test or set it to 'none'." % (p, enf)))
    ids = set(seen)
    for a in adrs:
        for ref in a["supersedes"] + ([a["superseded-by"]] if a.get("superseded-by") else []):
            if ref not in ids:
                res.append(("error", "%s references %s, which does not exist." % (a["_path"], ref)))
    for a in adrs:  # immutability against the last commit
        if a.get("status") != "accepted" and a.get("status") != "superseded":
            continue
        old_text = committed_text(root, a["_path"], base)
        if old_text is None:
            continue
        old = parse_text(old_text)
        if old.get("status") not in ("accepted", "superseded"):
            continue
        changed = [k for k in IMMUTABLE_KEYS if old.get(k) != a.get(k)]
        if old["_body"].strip() != a["_body"].strip():
            changed.append("body")
        if changed:
            res.append(("error", "%s is accepted and immutable, but %s changed since %s. Revert, then write a new ADR "
                                 "and run `adrtool.py supersede`." % (a["_path"], ", ".join(changed), base)))
    if unenforced:
        res.append(("warn", "%d accepted ADR(s) have enforced-by: none. Add a test where a machine can check the rule (skill gx-adr)." % unenforced))
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["new", "index", "find", "accept", "supersede", "link", "check"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--root")
    ap.add_argument("--modules", default="")
    ap.add_argument("--tags", default="")
    ap.add_argument("--deps", default="")
    ap.add_argument("--enforced-by", dest="enforced_by", default="")
    ap.add_argument("--module")
    ap.add_argument("--base", default="HEAD")
    ap.add_argument("--accept", action="store_true")
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args(argv)
    root = os.path.abspath(a.root) if a.root else repo_root(os.getcwd())
    if a.cmd == "new":
        if not a.args:
            print("Give a title: adrtool.py new \"Use X for Y\"")
            return 2
        a.title = " ".join(a.args)
        return cmd_new(root, a)
    if a.cmd == "index":
        print("Wrote " + os.path.relpath(write_index(root), root))
        return 0
    if a.cmd == "find":
        return cmd_find(root, a.args, a.module, a.all)
    if a.cmd == "accept":
        return cmd_accept(root, a.args[0]) if a.args else 2
    if a.cmd == "supersede":
        return cmd_supersede(root, a.args[0], a.args[1]) if len(a.args) == 2 else 2
    if a.cmd == "link":
        return cmd_link(root, a.args[0], a.args[1]) if len(a.args) == 2 else 2
    if a.cmd == "check":
        res = check(root, a.base)
        for sev, msg in res:
            print("[%s] %s" % (sev.upper(), msg))
        errs = sum(1 for s, _ in res if s == "error")
        print("adrtool check: %d error(s), %d warning(s)" % (errs, len(res) - errs))
        return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
