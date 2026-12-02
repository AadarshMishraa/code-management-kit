#!/usr/bin/env python3
"""Claude Code hook handler for the GX kit. Standard library only.

  gx_hook.py session-start   prints a context brief (memory + map status) into the session
  gx_hook.py post-edit       after Edit/Write: refresh the code map for that file, count edits
  gx_hook.py stop            before stopping: ask for tests if code changed without them, and for a memory checkpoint after N edits
  gx_hook.py pre-compact     before context compaction: auto-save a checkpoint to memory
  gx_hook.py route           on each prompt: inject the ADRs and modules the prompt touches, and a reuse-before-write reminder
  gx_hook.py guard           before an edit: deny edits to accepted ADRs, generated files and applied migrations

Hooks must never break a session: every failure path exits 0 silently.
"""
import datetime as _dt
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("CLAUDE_PROJECT_DIR") or os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
MEM = os.path.join(ROOT, ".claude", "memory")
STATE = os.path.join(ROOT, ".claude", "gx", "state")
DEFAULTS = {"test_nudge": True, "checkpoint_every_edits": 8, "brief_state_lines": 80, "auto_map": True,
            "arch_gate": True, "route_context": True, "guard": True}


def cfg():
    try:
        with open(os.path.join(ROOT, ".claude", "gx", "config.json")) as f:
            return {**DEFAULTS, **json.load(f)}
    except Exception:
        return dict(DEFAULTS)


def read_stdin():
    try:
        return json.load(sys.stdin)
    except Exception:
        return {}


def sh(args, timeout=20):
    try:
        return subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=timeout).stdout
    except Exception:
        return ""


def state_path(sid):
    os.makedirs(STATE, exist_ok=True)
    return os.path.join(STATE, f"{(sid or 'default')[:40]}.json")


def load_state(sid):
    try:
        with open(state_path(sid)) as f:
            return json.load(f)
    except Exception:
        return {"edits": [], "since_checkpoint": 0, "started": _dt.datetime.now().isoformat(timespec="minutes")}


def save_state(sid, st):
    try:
        with open(state_path(sid), "w") as f:
            json.dump(st, f)
    except Exception:
        pass


def head(path, n):
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
        return lines[:n], len(lines)
    except Exception:
        return None, 0


def latest_sessions(k=2):
    d = os.path.join(MEM, "sessions")
    try:
        files = sorted((f for f in os.listdir(d) if f.endswith(".md") and not f.startswith("_") and f != "TEMPLATE.md"), reverse=True)
    except Exception:
        return []
    return [os.path.join(d, f) for f in files[:k]]


def section(path, title, n=8):
    lines, _ = head(path, 400)
    if not lines:
        return []
    out, on = [], False
    for ln in lines:
        if ln.startswith("## "):
            on = ln[3:].strip().lower().startswith(title)
            continue
        if on and ln.strip():
            out.append(ln)
            if len(out) >= n:
                break
    return out


def arch_run():
    """Run the fast architecture checks without rebuilding the map. Returns (returncode, output lines)."""
    ap = os.path.join(HERE, "archcheck.py")
    if not os.path.exists(ap):
        return 0, []
    try:
        r = subprocess.run([sys.executable, ap, "fast", "--no-build", "--brief", "--root", ROOT],
                           cwd=ROOT, capture_output=True, text=True, timeout=25)
        return r.returncode, r.stdout.strip().splitlines()
    except Exception:
        return 0, []


def adr_module():
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import adrtool
    return adrtool


def load_map():
    try:
        with open(os.path.join(ROOT, ".claude", "map", "map.json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def session_start():
    c = cfg()
    out = ["# GX context brief (auto-generated at session start)", ""]
    branch = sh(["git", "rev-parse", "--abbrev-ref", "HEAD"]).strip()
    dirty = [l for l in sh(["git", "status", "--porcelain"]).splitlines() if l.strip()]
    if branch:
        out.append(f"Git: branch `{branch}`, {len(dirty)} uncommitted paths. Uncommitted files may be someone else's work.")
    st_lines, total = head(os.path.join(MEM, "CURRENT_STATE.md"), c["brief_state_lines"])
    if st_lines and any("YYYY-MM-DD by <session>" in l for l in st_lines[:4]):
        out += ["", "CURRENT_STATE.md is still the blank template. Initialise it this session from what you observe "
                "in the repo (skill: gx-project-memory)."]
    elif st_lines:
        out += ["", "## CURRENT_STATE.md" + (f" (first {len(st_lines)} of {total} lines)" if total > len(st_lines) else "")]
        out += st_lines
    else:
        out += ["", "No .claude/memory/CURRENT_STATE.md yet. Create it from the template before ending this session "
                "(skill: gx-project-memory)."]
    for p in latest_sessions(2):
        nxt = section(p, "next", 6)
        nv = section(p, "not verified", 4)
        out += ["", f"## Last session: {os.path.basename(p)}"]
        if nxt:
            out += ["Next:"] + nxt
        if nv:
            out += ["Not verified:"] + nv
    learn, n = head(os.path.join(MEM, "LEARNINGS.md"), 60)
    if learn:
        bullets = [l for l in learn if l.startswith("- ")][-10:]
        if bullets:
            out += ["", f"## Recent learnings ({len(bullets)} shown; full file: .claude/memory/LEARNINGS.md)"] + bullets
    pt = os.path.join(HERE, "prdtool.py")
    if os.path.exists(pt) and os.path.exists(os.path.join(ROOT, "docs", "prd", "01-prd.md")):
        ps = sh([sys.executable, pt, "status", "--root", ROOT], timeout=30).strip()
        if ps:
            out += ["", "## Project delivery status (docs/prd/STATUS.md)", ps,
                    "Work only on tasks that trace to an F-id in the PRD. Update STATUS.md before you stop "
                    "(skill: gx-project-bootstrap)."]
    cm = os.path.join(HERE, "codemap.py")
    if os.path.exists(cm) and c.get("auto_map", True):
        chk = sh([sys.executable, cm, "check"], timeout=60).strip().splitlines()
        if chk and chk[0].startswith("STALE"):
            sh([sys.executable, cm, "build"], timeout=120)
            out += ["", "Code map was stale and has been rebuilt: .claude/map/MAP.md"]
        elif chk:
            out += ["", "Code map: " + chk[0] + " Start navigation at .claude/map/MAP.md."]
    if c.get("arch_gate", True) and os.path.exists(os.path.join(HERE, "archcheck.py")):
        try:
            adrs = adr_module().active(adr_module().load_adrs(ROOT))
            if adrs:
                out += ["", "Decisions: %d active ADRs (docs/adr/INDEX.md). Before reopening a choice, adding a dependency or a "
                        "module, run `python3 .claude/gx/bin/adrtool.py find <topic>`." % len(adrs)]
            rc, lines = arch_run()
            bad = [l for l in lines if l.startswith("[ERROR]")]
            router = [l for l in lines if l.startswith("[WARN] docs: CLAUDE.md")]
            if bad:
                out += ["", "Architecture checks are failing at session start (fix before adding to the pile):"] + bad[:5]
            if router:
                out += ["", router[0]]
        except Exception:
            pass
    out += ["", "Protocol: plan non-trivial work with gx-feature-plan before editing; checkpoint memory with "
            "gx-project-memory before you stop or when asked; keep docs/architecture/system-design.md current "
            "(gx-system-design)."]
    print("\n".join(out))


TEST_RX = re.compile(r"(^|/)(tests?|__tests__|spec|e2e|cypress|integration_test|supabase/tests)(/|$)|(\.|_)(test|spec)\.[a-z]+$|_test\.(py|go|dart)$|(^|/)test_[^/]+\.py$", re.I)
CODE_EXT = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".py", ".dart", ".go", ".sql", ".kt", ".swift", ".rb", ".java", ".php", ".vue", ".svelte"}


def classify(rel):
    ext = os.path.splitext(rel)[1].lower()
    if ext not in CODE_EXT:
        return None
    if TEST_RX.search(rel):
        return "test"
    if rel.startswith((".claude/", "docs/")) or "/node_modules/" in rel or rel.endswith((".d.ts", ".config.js", ".config.ts")):
        return None
    return "code"


def is_memory(path):
    return os.path.abspath(path).startswith(os.path.abspath(MEM) + os.sep)


def post_edit():
    data = read_stdin()
    ti = data.get("tool_input") or {}
    path = ti.get("file_path") or ti.get("path") or ""
    if not path:
        return
    if not os.path.isabs(path):
        path = os.path.join(ROOT, path)
    sid = data.get("session_id")
    st = load_state(sid)
    if path.replace(os.sep, "/").endswith("docs/prd/STATUS.md"):
        st["status_touched"] = True
    if is_memory(path):
        st["since_checkpoint"] = 0
        st["last_checkpoint"] = _dt.datetime.now().isoformat(timespec="minutes")
    elif "/.claude/map/" not in path and "/.claude/gx/state/" not in path:
        rel = os.path.relpath(path, ROOT)
        if rel not in st["edits"]:
            st["edits"].append(rel)
        st["since_checkpoint"] = st.get("since_checkpoint", 0) + 1
        kind = classify(rel)
        if kind == "code":
            st["code_edits"] = st.get("code_edits", 0) + 1
        if kind == "code" and rel not in st.setdefault("untested", []):
            st["untested"].append(rel)
        elif kind == "test":
            st["tests_touched"] = st.get("tests_touched", 0) + 1
        cm = os.path.join(HERE, "codemap.py")
        if cfg().get("auto_map", True) and os.path.exists(cm) and os.path.exists(os.path.join(ROOT, ".claude", "map", "map.json")):
            sh([sys.executable, cm, "update", path], timeout=60)
    save_state(sid, st)


def stop():
    data = read_stdin()
    if data.get("stop_hook_active"):
        return
    sid = data.get("session_id")
    st = load_state(sid)
    n = st.get("since_checkpoint", 0)
    parts = []
    untested = st.get("untested", [])
    if untested and cfg().get("test_nudge", True):
        shown = ", ".join(untested[:8]) + (f" +{len(untested) - 8} more" if len(untested) > 8 else "")
        had = st.get("tests_touched", 0)
        parts.append(
            f"GX test gate: source files were edited this session ({shown}) and "
            + (f"only {had} test edit(s) were made." if had else "no test files were touched.")
            + " Before stopping, run the gx-test-feature skill on what changed: pick the applicable angles "
            "(happy path, boundaries, invalid input, permissions, tenant isolation, idempotency, concurrency, "
            "failure injection, data/migration, UI states, accessibility, old-client compatibility, performance, "
            "security), write the missing tests in the project's framework, run them, do the mutation check, and "
            "report the angle matrix. If a change genuinely needs no tests (docs, rename, config), say so and why.")
        st["untested"] = []
        st["tests_touched"] = 0
    if n >= int(cfg()["checkpoint_every_edits"]):
        st["since_checkpoint"] = 0
        recent = ", ".join(st["edits"][-8:])
        parts.append(
            f"GX checkpoint: {n} file edits since the last memory update ({recent}). Use gx-project-memory: "
            "append to today's .claude/memory/sessions/ file (done / verified / not verified / next), update "
            "CURRENT_STATE.md if status changed, add traps to LEARNINGS.md, and update "
            "docs/architecture/system-design.md if a component, API call or data flow changed. Keep it short.")
    if (st.get("code_edits", 0) and not st.get("status_touched") and not st.get("status_nudged")
            and os.path.exists(os.path.join(ROOT, "docs", "prd", "STATUS.md"))):
        st["status_nudged"] = True
        parts.append(
            "GX delivery status: code changed this session but docs/prd/STATUS.md was not updated. Update the task and "
            "feature rows you touched (state from the closed set; acceptance as 'n of N pass'; blockers with an owner "
            "and a fix date), then run `python3 .claude/gx/bin/prdtool.py check` and fix any drift. If the work traces to "
            "no F-id, say so: it is a defect in an existing feature or it needs a change request.")
    if cfg().get("arch_gate", True) and st.get("edits") and os.path.exists(os.path.join(HERE, "archcheck.py")):
        rc, lines = arch_run()
        bad = [l for l in lines if l.startswith("[ERROR]")]
        if rc != 0 and bad:
            parts.append("GX architecture gate: the fast checks fail. " + " | ".join(bad[:6]) +
                         " Fix these before stopping; the same checks fail CI. If a rule is wrong, change it through an ADR "
                         "(skill gx-adr), never by deleting the check.")
        data = load_map()
        if data:
            mods = {}
            for rel in st.get("edits", []):
                f = data["files"].get(rel)
                if f and classify(rel) == "code":
                    mods.setdefault(f["module"], []).append(rel)
            missing = []
            for m in mods:
                ctx = os.path.join(m, "CONTEXT.md")
                if (os.path.exists(os.path.join(ROOT, ctx)) and ctx not in st["edits"]
                        and m not in st.setdefault("ctx_nudged", [])):
                    missing.append(ctx)
                    st["ctx_nudged"].append(m)
            if missing:
                parts.append("GX context: you changed code in modules that have a CONTEXT.md (" + ", ".join(missing[:4]) +
                             "). If a public function, an invariant or a pitfall changed, update it now (skill gx-adr, 'Keep CONTEXT.md true'); "
                             "if none did, say so in your report.")
    if parts:
        save_state(sid, st)
        print(json.dumps({"decision": "block", "reason": " ALSO: ".join(parts)}))


def pre_compact():
    data = read_stdin()
    sid = data.get("session_id")
    st = load_state(sid)
    os.makedirs(os.path.join(MEM, "sessions"), exist_ok=True)
    now = _dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    status = sh(["git", "status", "--short"]).strip().splitlines()[:30]
    lines = [f"\n## Auto-checkpoint before compaction, {now} ({data.get('trigger', 'auto')})",
             f"Session started {st.get('started', '?')}; files edited: {', '.join(st['edits'][-30:]) or 'none'}",
             "git status:", *[f"    {s}" for s in status],
             "This entry is mechanical. The agent should replace it with a real summary via gx-project-memory."]
    try:
        with open(os.path.join(MEM, "sessions", "_autosave.md"), "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    except Exception:
        pass


STOPWORDS = set("""the and for with from this that these those please can you could would should make add create build implement
write change update fix new into use using need want have has are its not just also when then than some any all
our your their them they what which where how why who""".split())
MIGRATION_RX = re.compile(r"(^|/)(supabase/migrations|migrations|prisma/migrations|db/migrate|alembic/versions)/")


def route():
    data = read_stdin()
    prompt = (data.get("prompt") or "").strip()
    if not prompt or not cfg().get("route_context", True):
        return
    toks = [t for t in re.findall(r"[a-zA-Z][a-zA-Z0-9_-]{3,}", prompt.lower()) if t not in STOPWORDS][:12]
    if not toks:
        return
    lines = []
    try:
        am = adr_module()
        for a in am.search(ROOT, toks)[:4]:
            lines.append("- %s %s -> %s" % (a["id"], a.get("title", ""), am.applies_line(a) or a["_path"]))
    except Exception:
        pass
    mods = []
    mp = load_map()
    if mp:
        for rel, f in mp["files"].items():
            m = f["module"]
            hay = (m + " " + " ".join(f.get("symbols", []))).lower()
            if m not in [x for x, _ in mods] and any(t in hay for t in toks):
                ctx = os.path.join(m, "CONTEXT.md")
                mods.append((m, ctx if os.path.exists(os.path.join(ROOT, ctx)) else None))
            if len(mods) >= 3:
                break
    out = []
    if lines:
        out += ["GX routing: decisions that apply to this request (read the ADR before deviating; a conflict means stop and ask):"] + lines
    if mods:
        out.append("GX routing: likely modules: " + "; ".join(m + (" (read " + c + ")" if c else "") for m, c in mods))
    if re.search(r"\b(add|create|build|implement|write|introduce|new)\b", prompt, re.I):
        out.append("GX reuse gate: before writing a new function, component, table or dependency, search first "
                   "(`python3 .claude/gx/bin/codemap.py find <term>`, skill gx-reuse-check) and state REUSE / EXTEND / NEW in your plan.")
    if out:
        print("\n".join(out))


def guard():
    data = read_stdin()
    ti = data.get("tool_input") or {}
    path = ti.get("file_path") or ti.get("path") or ti.get("notebook_path") or ""
    if not path or not cfg().get("guard", True):
        return
    if not os.path.isabs(path):
        path = os.path.join(ROOT, path)
    rel = os.path.relpath(path, ROOT).replace(os.sep, "/")
    if rel.startswith(".."):
        return
    reason = None
    if rel == "docs/adr/INDEX.md":
        reason = "docs/adr/INDEX.md is generated. Run `python3 .claude/gx/bin/adrtool.py index` instead of editing it."
    elif rel.startswith(".claude/map/"):
        reason = "The code map is generated. Run `python3 .claude/gx/bin/codemap.py build` instead of editing it."
    elif re.match(r"^docs/adr/\d{3,4}-.+\.md$", rel) and os.path.exists(path):
        try:
            meta = adr_module().parse_text(open(path, encoding="utf-8").read())
            if meta.get("status") in ("accepted", "superseded"):
                reason = ("%s is %s and immutable. To change the decision write a new ADR (`adrtool.py new \"...\"`) and run "
                          "`adrtool.py supersede OLD NEW`. To link a test later use `adrtool.py link ADR-NNNN <test path>`."
                          % (rel, meta.get("status")))
        except Exception:
            pass
    elif MIGRATION_RX.search(rel) and os.path.exists(path):
        r = subprocess.run(["git", "cat-file", "-e", "HEAD:" + rel], cwd=ROOT, capture_output=True)
        if r.returncode == 0:
            reason = ("%s is already committed. Migrations are forward-only: add a new migration instead of editing an applied one "
                      "(skill gx-database-design)." % rel)
    if reason:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": reason}}))


if __name__ == "__main__":
    try:
        {"session-start": session_start, "post-edit": post_edit, "stop": stop,
         "pre-compact": pre_compact, "route": route, "guard": guard}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: None)()
    except Exception:
        pass
    sys.exit(0)
