#!/usr/bin/env python3
"""archcheck: turn written architecture decisions into checks that fail. Standard library only.

  archcheck.py fast          boundaries + adr + docs + deps   (what the Stop hook and CI run)
  archcheck.py all           fast + dupes + learnings         (what CI and reviewers run)
  archcheck.py boundaries    module rules, public-entry rule and layer order, from the code map
  archcheck.py adr           ADR frontmatter, links, enforced-by files, immutability
  archcheck.py docs          size caps, CONTEXT.md contracts, ADR index freshness
  archcheck.py deps          a new dependency needs an ADR (baseline: --baseline)
  archcheck.py dupes         copy-pasted blocks and same-named exports across files
  archcheck.py learnings     areas with 3+ LEARNINGS entries: time to promote to a rule or skill

Options: --root <repo>  --strict (warnings fail)  --brief (short output for hooks)  --json
         --no-build (never rebuild the code map; hooks use this)  --baseline (deps only: record the current set)
         --base <git ref> (ADR immutability is checked against this ref; default HEAD; CI passes the PR base)
Rules live in .claude/gx/arch.json. Exit code 1 when there are errors (or warnings with --strict).
"""
import argparse
import fnmatch
import hashlib
import json
import os
import re
import subprocess
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import adrtool  # noqa: E402

DEFAULTS = {
    "router": {"file": "CLAUDE.md", "max_lines": 120},
    "docs": {"size_severity": "warn", "context_max_lines": 60, "state_max_lines": 150,
             "session_max_lines": 60, "learnings_max_lines": 200, "decision_entry_max_lines": 12},
    "boundaries": {"enforce_public_entry": False, "public_entry": ["index.*", "__init__.py", "mod.rs", "lib.rs"],
                   "modules": {}, "layers": []},
    "dependencies": {"baseline": ".claude/gx/deps.baseline.json", "enforce": True},
    "dupes": {"window": 6, "min_lines": 12, "max_files_per_block": 6,
              "ignore": ["**/*.sql", "**/migrations/**", "**/*.md", "**/*.json", "**/*.lock", "**/*.d.ts",
                         "**/dist/**", "**/build/**", "**/generated/**", "**/*.min.js"]},
}
TEST_PATH = re.compile(r"(^|/)(tests?|__tests__|spec|e2e|fixtures?|seeds?|manual-tests|load-tests|cypress)(/|$)|\.(test|spec)\.|_test\.|(^|/)test_", re.I)
SKIP_DIRS = {"node_modules", ".git", ".claude", "dist", "build", ".next", "venv", ".venv", "__pycache__", "vendor", "Pods", ".dart_tool"}
COMMON_EXPORTS = {"default", "handler", "get", "post", "put", "delete", "patch", "config", "metadata", "middleware",
                  "main", "index", "app", "page", "layout", "props", "types", "constants", "utils", "init", "setup",
                  "render", "loading", "error", "route", "schema", "client", "server", "router"}


def merge(base, extra):
    out = dict(base)
    for k, v in (extra or {}).items():
        out[k] = merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def load_cfg(root):
    try:
        with open(os.path.join(root, ".claude", "gx", "arch.json"), encoding="utf-8") as f:
            return merge(DEFAULTS, json.load(f))
    except Exception:
        return merge(DEFAULTS, {})


def sh(args, cwd, timeout=60):
    try:
        return subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    except Exception:
        return None


def read_lines(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().splitlines()
    except Exception:
        return None


def user_excludes(root):
    """Globs from .claude/gx/config.json 'exclude', shared with codemap (worktree copies, backups, builds)."""
    try:
        with open(os.path.join(root, ".claude", "gx", "config.json"), encoding="utf-8") as f:
            return list(json.load(f).get("exclude", []))
    except Exception:
        return []


def tracked_files(root):
    import fnmatch
    ex = user_excludes(root)
    r = sh(["git", "ls-files", "-co", "--exclude-standard"], root)
    if r and r.stdout.strip():
        out = [x for x in r.stdout.splitlines() if not set(x.split("/")[:-1]) & SKIP_DIRS]
    else:
        out = []
        for d, dirs, names in os.walk(root):
            dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.startswith(".")]
            for n in names:
                out.append(os.path.relpath(os.path.join(d, n), root).replace(os.sep, "/"))
    if ex:
        out = [x for x in out if not any(fnmatch.fnmatch(x, g) for g in ex)]
    return out


# ------------------------------------------------------------------------ the code map

def load_map(root, build):
    out = os.path.join(root, ".claude", "map", "map.json")
    cm = os.path.join(HERE, "codemap.py")
    if build and os.path.exists(cm):
        chk = sh([sys.executable, cm, "check", "--root", root], root)
        if chk is None or chk.returncode != 0:
            sh([sys.executable, cm, "build", "--root", root], root, timeout=120)
    try:
        with open(out, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


# --------------------------------------------------------------------------- boundaries

def check_boundaries(root, cfg, data, res):
    b = cfg["boundaries"]
    rules, layers = b["modules"], b["layers"]
    if not rules and not layers:
        res.append(("info", "boundaries: no rules in .claude/gx/arch.json yet. Add them (skill gx-arch-tests); until then module boundaries are not enforced."))
        return
    if not data:
        res.append(("info", "boundaries: no code map; run `python3 .claude/gx/bin/codemap.py build`."))
        return
    layer_idx = {}
    for i, layer in enumerate(layers):
        for m in layer.get("modules", []):
            layer_idx[m] = i
    groups = defaultdict(list)
    files = data["files"]
    for rel, f in files.items():
        if TEST_PATH.search(rel):
            continue
        sm = f["module"]
        for d in f.get("deps", []):
            if d not in files or TEST_PATH.search(d):
                continue
            dm = files[d]["module"]
            if dm == sm:
                continue
            if sm in rules and dm not in rules[sm].get("may_import", []):
                groups[("module", sm, dm)].append((rel, d))
            if b["enforce_public_entry"] and dm in rules:
                entries = rules[dm].get("public_entry", b["public_entry"])
                if not any(fnmatch.fnmatch(os.path.basename(d), p) for p in entries):
                    groups[("entry", sm, dm)].append((rel, d))
            if sm in layer_idx and dm in layer_idx and layer_idx[dm] < layer_idx[sm]:
                groups[("layer", sm, dm)].append((rel, d))
    for (kind, sm, dm), edges in sorted(groups.items()):
        ex = "; ".join("%s -> %s" % e for e in edges[:3]) + (" (+%d more)" % (len(edges) - 3) if len(edges) > 3 else "")
        if kind == "module":
            allowed = ", ".join(rules[sm].get("may_import", [])) or "nothing"
            res.append(("error", "boundaries: %s imports %s, which its rule does not allow. May import: %s. %s. "
                                 "Fix: call through an allowed module, or change the rule with a new ADR." % (sm, dm, allowed, ex)))
        elif kind == "entry":
            res.append(("error", "boundaries: %s reaches into %s past its public entry (%s). %s. Import from the module's index file instead."
                        % (sm, dm, ", ".join(rules[dm].get("public_entry", b["public_entry"])), ex)))
        else:
            res.append(("error", "boundaries: lower layer %s imports higher layer %s. %s. Dependencies point down, never up."
                        % (sm, dm, ex)))
    for m in rules:
        if not any(f["module"] == m for f in files.values()):
            res.append(("warn", "boundaries: rule for module '%s' matches no files. Rename it to a module in .claude/map/MAP.md." % m))


# ------------------------------------------------------------------------------- docs

def sev_size(cfg):
    return "error" if cfg["docs"].get("size_severity") == "error" else "warn"


def check_docs(root, cfg, data, res):
    d = cfg["docs"]
    sz = sev_size(cfg)
    router = os.path.join(root, cfg["router"]["file"])
    lines = read_lines(router)
    if lines is not None and len(lines) > cfg["router"]["max_lines"]:
        res.append((sz, "docs: %s is %d lines (cap %d). It loads every session. Keep rules and pointers only; move open items to "
                        ".claude/memory/ and detail to docs/." % (cfg["router"]["file"], len(lines), cfg["router"]["max_lines"])))
    mem = os.path.join(root, ".claude", "memory")
    caps = [("CURRENT_STATE.md", d["state_max_lines"]), ("LEARNINGS.md", d["learnings_max_lines"])]
    for name, cap in caps:
        ln = read_lines(os.path.join(mem, name))
        if ln is not None and len(ln) > cap:
            res.append((sz, "docs: .claude/memory/%s is %d lines (cap %d). Condense it." % (name, len(ln), cap)))
    try:
        for n in sorted(os.listdir(os.path.join(mem, "sessions"))):
            ln = read_lines(os.path.join(mem, "sessions", n))
            if n.endswith(".md") and not n.startswith("_") and n != "TEMPLATE.md" and ln is not None and len(ln) > d["session_max_lines"]:
                res.append((sz, "docs: .claude/memory/sessions/%s is %d lines (cap %d)." % (n, len(ln), d["session_max_lines"])))
    except Exception:
        pass
    dl = read_lines(os.path.join(mem, "DECISIONS.md"))
    if dl:
        cur, start, n = None, 0, 0
        for i, ln in enumerate(dl + ["## end"]):
            if ln.startswith("## "):
                if cur and n > d["decision_entry_max_lines"] and re.match(r"## \d{4}-", cur):
                    res.append((sz, "docs: DECISIONS.md entry '%s' is %d lines (cap %d). Big decisions get an ADR."
                                % (cur[3:60], n, d["decision_entry_max_lines"])))
                cur, n = ln, 0
            elif ln.strip():
                n += 1
    # CONTEXT.md contracts
    sym_by_dir = defaultdict(set)
    if data:
        for rel, f in data["files"].items():
            parts = rel.split("/")
            for i in range(1, len(parts)):
                sym_by_dir["/".join(parts[:i])].update(f.get("symbols", []))
    adr_ids = {a.get("id") for a in adrtool.load_adrs(root)}
    for rel in tracked_files(root):
        if os.path.basename(rel) != "CONTEXT.md":
            continue
        ln = read_lines(os.path.join(root, rel)) or []
        if len(ln) > d["context_max_lines"]:
            res.append((sz, "docs: %s is %d lines (cap %d). Keep it to purpose, API, invariants, pitfalls." % (rel, len(ln), d["context_max_lines"])))
        text = "\n".join(ln)
        for label in ("Purpose", "Public API", "Invariants", "Do not"):
            if not re.search(r"(^|\n)\s*(#+\s*)?%s\s*:?" % re.escape(label), text, re.I):
                res.append(("warn", "docs: %s has no '%s' section." % (rel, label)))
        for ref in set(re.findall(r"ADR-\d{4}", text)):
            if ref not in adr_ids:
                res.append(("error", "docs: %s cites %s, which does not exist." % (rel, ref)))
        m = re.search(r"Public API\s*:?\s*\n?(.*?)(?:\n\s*\n|\n(?:[A-Z][\w ]*:)|\Z)", text, re.I | re.S)
        mdir = os.path.dirname(rel)
        if m and data and sym_by_dir.get(mdir):
            missing = []
            for item in m.group(1).replace("\n", ",").split(","):
                name = re.sub(r"\(.*?\)", "", item).strip().strip("`*- ").strip()
                if re.fullmatch(r"[A-Za-z_$][\w$]*", name) and name not in sym_by_dir[mdir] and name.lower() not in ("none", "tbd", "todo"):
                    missing.append(name)
            if missing:
                res.append(("warn", "docs: %s lists API %s, but the code does not export %s. The doc or the code is stale."
                            % (rel, ", ".join(missing[:6]), "them" if len(missing) > 1 else "it")))
    # ADR index freshness
    idx = os.path.join(root, adrtool.ADR_DIR, "INDEX.md")
    adrs = adrtool.load_adrs(root)
    if adrs or os.path.exists(idx):
        cur = ""
        try:
            with open(idx, encoding="utf-8") as f:
                cur = f.read()
        except Exception:
            pass
        if cur != adrtool.render_index(adrs):
            res.append(("error", "docs: docs/adr/INDEX.md is out of date. Run `python3 .claude/gx/bin/adrtool.py index`."))
    if data:
        mods = {f["module"] for f in data["files"].values()}
        for a in adrs:
            for m in a["modules"]:
                if not any(x == m or x.startswith(m + "/") for x in mods):
                    res.append(("warn", "docs: %s names module '%s', which is not in the code map." % (a["_path"], m)))


# ------------------------------------------------------------------------------- deps

def parse_manifest(root, rel):
    path = os.path.join(root, rel)
    base = os.path.basename(rel)
    names = set()
    try:
        text = open(path, encoding="utf-8", errors="replace").read()
    except Exception:
        return names
    if base == "package.json":
        try:
            j = json.loads(text)
            for k in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
                names |= set((j.get(k) or {}).keys())
        except Exception:
            pass
    elif base.startswith("requirements") and base.endswith(".txt"):
        for ln in text.splitlines():
            ln = ln.split("#")[0].strip()
            m = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)", ln)
            if m and not ln.startswith("-"):
                names.add(m.group(1).lower())
    elif base == "pyproject.toml":
        for m in re.finditer(r'^\s*"([A-Za-z0-9][A-Za-z0-9._-]*)\s*[<>=!~\[;]?', text, re.M):
            names.add(m.group(1).lower())
        sec = re.search(r"\[tool\.poetry\.(?:dev-)?dependencies\](.*?)(?:\n\[|\Z)", text, re.S)
        if sec:
            names |= {k.lower() for k in re.findall(r"^([A-Za-z0-9._-]+)\s*=", sec.group(1), re.M) if k.lower() != "python"}
    elif base == "pubspec.yaml":
        on = False
        for ln in text.splitlines():
            if re.match(r"^(dependencies|dev_dependencies):\s*$", ln):
                on = True
                continue
            if on and re.match(r"^\S", ln):
                on = False
            m = re.match(r"^  ([A-Za-z0-9_]+):", ln)
            if on and m and m.group(1) not in ("flutter", "flutter_test", "sdk"):
                names.add(m.group(1))
    return names


def manifests(root):
    out = {}
    for rel in tracked_files(root):
        b = os.path.basename(rel)
        if b in ("package.json", "pyproject.toml", "pubspec.yaml") or (b.startswith("requirements") and b.endswith(".txt")):
            out[rel] = sorted(parse_manifest(root, rel))
    return out


def adr_covers(adrs, name):
    rx = re.compile(r"(?<![\w@/-])" + re.escape(name) + r"(?![\w-])", re.I)
    for a in adrs:
        if name.lower() in [x.lower() for x in a["dependencies"]]:
            return a["id"]
        if rx.search(a.get("title", "") + "\n" + a["_body"]):
            return a["id"]
    return None


def check_deps(root, cfg, res, baseline=False):
    cur = manifests(root)
    bpath = os.path.join(root, cfg["dependencies"]["baseline"])
    adrs = adrtool.load_adrs(root)
    if baseline:
        os.makedirs(os.path.dirname(bpath), exist_ok=True)
        with open(bpath, "w", encoding="utf-8") as f:
            json.dump({"manifests": cur}, f, indent=2, sort_keys=True)
            f.write("\n")
        total = sum(len(v) for v in cur.values())
        res.append(("info", "deps: baseline written for %d manifest(s), %d dependencies, to %s." % (len(cur), total, cfg["dependencies"]["baseline"])))
        return
    if not cfg["dependencies"].get("enforce", True):
        return
    try:
        with open(bpath, encoding="utf-8") as f:
            base = json.load(f).get("manifests", {})
    except Exception:
        res.append(("info", "deps: no baseline yet. Run `python3 .claude/gx/bin/archcheck.py deps --baseline` once to grandfather current dependencies."))
        return
    for rel, names in sorted(cur.items()):
        known = set(base.get(rel, []))
        new = [n for n in names if n not in known]
        for n in new:
            ident = adr_covers(adrs, n)
            if not ident:
                res.append(("error", "deps: new dependency '%s' in %s has no ADR. Record why: `adrtool.py new \"Use %s for ...\" --deps %s`, "
                                     "then refresh the baseline with `archcheck.py deps --baseline`." % (n, rel, n, n)))


# ------------------------------------------------------------------------------ dupes

TRIVIAL = re.compile(r"^[\s{}()\[\];,]*$")
IMPORTISH = re.compile(r"^\s*(import\s|from\s.+\simport\s|const\s.+=\s*require\(|#include|using\s|package\s)")


def normalised(path):
    ln = read_lines(path)
    if ln is None or len(ln) > 4000:
        return []
    out = []
    for i, raw in enumerate(ln, 1):
        s = raw.strip()
        if not s or TRIVIAL.match(s) or s.startswith(("//", "#", "*", "/*", "--")) or IMPORTISH.match(s):
            continue
        out.append((i, re.sub(r"\s+", " ", s)))
    return out


def check_dupes(root, cfg, data, res):
    c = cfg["dupes"]
    k = c["window"]
    files = [f for f in tracked_files(root)
             if os.path.splitext(f)[1].lower() in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".py", ".dart", ".go", ".kt", ".swift", ".rb", ".java", ".php", ".vue", ".svelte")
             and not TEST_PATH.search(f) and not any(fnmatch.fnmatch(f, g) for g in c["ignore"])]
    table = defaultdict(list)
    lines = {}
    for rel in files:
        n = normalised(os.path.join(root, rel))
        lines[rel] = n
        for i in range(len(n) - k + 1):
            h = hashlib.sha1("\n".join(x[1] for x in n[i:i + k]).encode()).hexdigest()[:16]
            table[h].append((rel, i))
    pairs = defaultdict(set)
    for h, locs in table.items():
        fs = {f for f, _ in locs}
        if len(fs) < 2 or len(fs) > c["max_files_per_block"]:
            continue
        for a in locs:
            for b in locs:
                if a[0] < b[0]:
                    pairs[(a[0], b[0])].add((a[1], b[1]))
    found = []
    for (fa, fb), idxs in pairs.items():
        starts = sorted(idxs)
        runs, cur = [], [starts[0]]
        for s in starts[1:]:
            if s[0] == cur[-1][0] + 1 and s[1] == cur[-1][1] + 1:
                cur.append(s)
            else:
                runs.append(cur)
                cur = [s]
        runs.append(cur)
        for r in runs:
            length = len(r) + k - 1
            if length >= c["min_lines"]:
                a0, b0 = r[0]
                found.append((length, fa, lines[fa][a0][0], lines[fa][a0 + length - 1][0], fb, lines[fb][b0][0], lines[fb][b0 + length - 1][0]))
    for length, fa, a1, a2, fb, b1, b2 in sorted(found, reverse=True)[:10]:
        res.append(("warn", "dupes: %d near-identical lines in %s:%d-%d and %s:%d-%d. Extract one shared function and reuse it (skill gx-reuse-check)."
                    % (length, fa, a1, a2, fb, b1, b2)))
    if len(found) > 10:
        res.append(("warn", "dupes: %d more duplicated blocks not shown." % (len(found) - 10)))
    if data:
        by = defaultdict(list)
        for rel, f in data["files"].items():
            if TEST_PATH.search(rel) or any(fnmatch.fnmatch(rel, g) for g in c["ignore"]):
                continue
            for s in f.get("symbols", []):
                if len(s) >= 4 and s.lower() not in COMMON_EXPORTS:
                    by[s].append(rel)
        shown = 0
        for s, fl in sorted(by.items()):
            if len(set(fl)) >= 2 and shown < 8:
                res.append(("warn", "dupes: '%s' is exported from %s. Two functions with one name usually means one is a copy." % (s, ", ".join(sorted(set(fl))[:4]))))
                shown += 1


# ------------------------------------------------------------------------- learnings

def check_learnings(root, res):
    ln = read_lines(os.path.join(root, ".claude", "memory", "LEARNINGS.md")) or []
    by = defaultdict(list)
    for x in ln:
        m = re.match(r"^- \d{4}-\d{2}-\d{2}\s+\[([^\]]+)\]\s+(.*)$", x)
        if m:
            by[m.group(1).strip().lower()].append(m.group(2)[:80])
    for area, items in sorted(by.items()):
        if len(items) >= 3:
            res.append(("info", "learnings: %d entries on '%s'. Promote them to a convention, an ADR with a test, or a skill so the agent stops "
                                "relearning it (gx-project-memory, 'Promote repeated learnings')." % (len(items), area)))


# ------------------------------------------------------------------------------ main

def run(root, cmds, a):
    cfg = load_cfg(root)
    res = []
    data = None
    if any(c in cmds for c in ("boundaries", "docs", "dupes")):
        data = load_map(root, build=not a.no_build)
    if "boundaries" in cmds:
        check_boundaries(root, cfg, data, res)
    if "adr" in cmds:
        res.extend(adrtool.check(root, a.base))
    if "docs" in cmds:
        check_docs(root, cfg, data, res)
    if "deps" in cmds:
        check_deps(root, cfg, res, baseline=a.baseline)
    if "dupes" in cmds:
        check_dupes(root, cfg, data, res)
    if "learnings" in cmds:
        check_learnings(root, res)
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["fast", "all", "boundaries", "adr", "docs", "deps", "dupes", "learnings"])
    ap.add_argument("--root")
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--brief", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--no-build", action="store_true")
    ap.add_argument("--baseline", action="store_true")
    ap.add_argument("--base", default="HEAD", help="git ref for the ADR immutability check (CI: the PR base)")
    a = ap.parse_args(argv)
    root = os.path.abspath(a.root) if a.root else adrtool.repo_root(os.getcwd())
    cmds = {"fast": ["boundaries", "adr", "docs", "deps"],
            "all": ["boundaries", "adr", "docs", "deps", "dupes", "learnings"]}.get(a.cmd, [a.cmd])
    res = run(root, cmds, a)
    errs = [m for s, m in res if s == "error"]
    warns = [m for s, m in res if s == "warn"]
    infos = [m for s, m in res if s == "info"]
    failed = bool(errs) or (a.strict and bool(warns))
    if a.json:
        print(json.dumps({"ok": not failed, "errors": errs, "warnings": warns, "info": infos}, indent=2))
        return 1 if failed else 0
    out = ["archcheck %s: %d error(s), %d warning(s)%s" % (a.cmd, len(errs), len(warns), " (warnings count: --strict)" if a.strict else "")]
    out += ["[ERROR] " + m for m in errs] + ["[WARN] " + m for m in warns] + ["[info] " + m for m in infos]
    if a.brief and len(out) > 13:
        out = out[:12] + ["... %d more lines; run `python3 .claude/gx/bin/archcheck.py %s` for all." % (len(out) - 12, a.cmd)]
    print("\n".join(out))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
