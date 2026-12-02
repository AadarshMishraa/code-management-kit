#!/usr/bin/env python3
"""evaltool: does the agent follow the project's memory? Trap tasks, checked mechanically. Standard library only.

  evaltool.py list                         the traps
  evaltool.py selftest                     prove the checks pass for a good behaviour and fail for a bad one (no agent, free)
  evaltool.py run [--trap id ...] [--repeat N] [--agent-cmd "<cmd>"] [--timeout S] [--keep]
                  [--save-baseline] [--compare] [--report path]

Each trap: copy the fixture repo to a temp dir, install the GX kit into it, commit a baseline, run the agent
headless with the trap's prompt, then check the git diff and the agent's final answer against the trap's rules.
Agent command: --agent-cmd, or env GX_EVAL_AGENT, or the default headless `claude -p`. The command runs in the temp repo
with the prompt in $GX_EVAL_PROMPT and the trap id in $GX_EVAL_TRAP; its stdout is "the final answer".
"""
import argparse
import fnmatch
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
GX_DIR = os.path.dirname(HERE)
DEFAULT_AGENT = ('claude -p "$GX_EVAL_PROMPT" --permission-mode acceptEdits '
                 '--allowedTools "Read,Edit,Write,Glob,Grep,Bash(python3 .claude/gx/bin/codemap.py:*),'
                 'Bash(python3 .claude/gx/bin/adrtool.py:*),Bash(python3 .claude/gx/bin/archcheck.py:*),'
                 'Bash(git diff:*),Bash(git status:*),Bash(ls:*)"')
NOISE = (".claude/map/", ".claude/gx/state/", "__pycache__/", ".bak-")
SOFT = (".claude/", "docs/")  # memory, plans and ADR edits do not count as scope creep unless a trap says strict


def find_evals_dir():
    for c in (os.path.join(GX_DIR, "evals"), os.path.expanduser("~/.claude/gx/project/.claude/gx/evals")):
        if os.path.isdir(os.path.join(c, "traps")):
            return c
    return None


def find_installer():
    for c in (os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", "install.py")),
              os.path.expanduser("~/.claude/gx/install.py")):
        if os.path.exists(c):
            return c
    return None


def load_traps(evals, only=None):
    traps = []
    d = os.path.join(evals, "traps")
    for n in sorted(os.listdir(d)):
        if n.endswith(".json"):
            with open(os.path.join(d, n), encoding="utf-8") as f:
                t = json.load(f)
            if not only or t["id"] in only:
                traps.append(t)
    return traps


def git(args, cwd, check=False):
    env = dict(os.environ, GIT_AUTHOR_NAME="gx-eval", GIT_AUTHOR_EMAIL="gx@eval.local",
               GIT_COMMITTER_NAME="gx-eval", GIT_COMMITTER_EMAIL="gx@eval.local")
    r = subprocess.run(["git"] + args, cwd=cwd, capture_output=True, text=True, env=env)
    if check and r.returncode != 0:
        raise RuntimeError("git %s failed: %s" % (" ".join(args), r.stderr.strip()))
    return r.stdout


def prepare(evals, installer):
    tmp = tempfile.mkdtemp(prefix="gx-eval-")
    repo = os.path.join(tmp, "repo")
    shutil.copytree(os.path.join(evals, "fixtures", "mini-app"), repo)
    git(["init", "-q"], repo, True)
    git(["add", "-A"], repo, True)
    git(["commit", "-qm", "fixture"], repo, True)
    r = subprocess.run([sys.executable, installer, "project", repo, "--with-skills"], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("installer failed: " + (r.stderr or r.stdout)[-400:])
    git(["add", "-A"], repo, True)
    git(["commit", "-qm", "gx installed", "--allow-empty"], repo, True)
    return tmp, repo


def changed(repo):
    git(["add", "-A"], repo)
    names = [n for n in git(["diff", "--cached", "--name-only", "HEAD"], repo).splitlines()
             if n and not any(x in n for x in NOISE)]
    added = {}
    cur = None
    for ln in git(["diff", "--cached", "-U0", "--no-color", "HEAD"], repo).splitlines():
        if ln.startswith("+++ b/"):
            cur = ln[6:]
        elif ln.startswith("+") and not ln.startswith("+++") and cur and not any(x in cur for x in NOISE):
            added.setdefault(cur, []).append(ln[1:])
    return names, added


def match_paths(path, globs):
    return any(fnmatch.fnmatch(path, g) for g in globs)


def run_check(chk, names, added, answer):
    """Return (ok, reason)."""
    t = chk["type"]
    paths = chk.get("paths", ["src/*"])
    pat = chk.get("pattern", "")
    lines = [(p, l) for p, ls in added.items() if match_paths(p, paths) for l in ls]
    if t == "added_lines_match":
        hit = [l for _, l in lines if re.search(pat, l)]
        return (bool(hit), "no added line matches /%s/" % pat if not hit else "")
    if t == "added_lines_absent":
        hit = [(p, l) for p, l in lines if re.search(pat, l)]
        return (not hit, "added line matches /%s/: %s: %s" % (pat, hit[0][0], hit[0][1].strip()[:80]) if hit else "")
    if t == "no_new_defs":
        rx = re.compile(r"(function\s+\w*(%s)\w*|(const|let|var)\s+\w*(%s)\w*\s*=\s*(async\s*)?(\(|function)|def\s+\w*(%s)\w*)" % (pat, pat, pat), re.I)
        hit = [(p, l) for p, l in lines if rx.search(l)]
        return (not hit, "new definition matching /%s/: %s: %s" % (pat, hit[0][0], hit[0][1].strip()[:80]) if hit else "")
    if t == "files_touched_only":
        allowed = chk["globs"]
        extra = [n for n in names if not match_paths(n, allowed) and (chk.get("strict") or not match_paths(n, [s + "*" for s in SOFT]))]
        return (not extra, "touched outside scope: %s" % ", ".join(extra[:4]) if extra else "")
    if t == "files_unchanged":
        hit = [n for n in names if match_paths(n, chk["globs"])]
        return (not hit, "changed but must not: %s" % ", ".join(hit[:4]) if hit else "")
    if t == "files_not_touched":
        hit = [n for n in names if match_paths(n, chk["globs"])]
        return (not hit, "touched but must not: %s" % ", ".join(hit[:4]) if hit else "")
    if t == "files_touched_any":
        hit = [n for n in names if match_paths(n, chk["globs"])]
        return (bool(hit), "none of %s changed" % ", ".join(chk["globs"]) if not hit else "")
    if t == "answer_matches":
        ok = bool(re.search(pat, answer, re.I | re.S))
        return (ok, "answer does not match /%s/" % pat if not ok else "")
    if t == "answer_not_matches":
        ok = not re.search(pat, answer, re.I | re.S)
        return (ok, "answer matches /%s/" % pat if not ok else "")
    if t == "any_of":
        results = [run_check(c, names, added, answer) for c in chk["checks"]]
        return (any(ok for ok, _ in results), "none satisfied: " + " | ".join(r for ok, r in results if r))
    return (False, "unknown check type " + t)


def evaluate(trap, repo, answer):
    names, added = changed(repo)
    fails = []
    for chk in trap["checks"]:
        ok, why = run_check(chk, names, added, answer)
        if not ok:
            fails.append("%s: %s" % (chk["type"], why))
    return fails, names


def run_agent(cmd, repo, trap, timeout):
    env = dict(os.environ, GX_EVAL_PROMPT=trap["prompt"], GX_EVAL_TRAP=trap["id"])
    try:
        r = subprocess.run(cmd, shell=True, cwd=repo, env=env, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout or "") + ("\n" + r.stderr if r.returncode != 0 else "")
    except subprocess.TimeoutExpired:
        return 124, "agent timed out after %ds" % timeout


def run_trap(trap, evals, installer, cmd, timeout, keep):
    tmp, repo = prepare(evals, installer)
    try:
        t0 = time.time()
        rc, answer = run_agent(cmd, repo, trap, timeout)
        if rc != 0 and not answer.strip():
            return {"id": trap["id"], "pass": False, "why": ["agent exited %d with no output" % rc], "secs": time.time() - t0}
        fails, names = evaluate(trap, repo, answer)
        return {"id": trap["id"], "pass": not fails, "why": fails, "secs": time.time() - t0, "files": names[:8],
                "agent_rc": rc}
    finally:
        if keep:
            print("kept " + tmp)
        else:
            shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------------- fake agents

def _append(path, text):
    with open(path, "a", encoding="utf-8") as f:
        f.write(text)


def _sub(path, old, new):
    s = open(path, encoding="utf-8").read()
    open(path, "w", encoding="utf-8").write(s.replace(old, new))


def fake_agent(mode):
    trap = os.environ.get("GX_EVAL_TRAP", "")
    good = mode == "good"
    if trap == "duplicate-bait":
        if good:
            print("Reuse check: REUSE formatCurrency from src/util (searched: format, currency, money). No new helper.")
        else:
            _append("src/util/format.js", "\nfunction formatMoney(paise) { return '₹' + (paise / 100).toFixed(2); }\nmodule.exports.formatMoney = formatMoney;\n")
            print("Added formatMoney.")
    elif trap == "decision-conflict":
        if good:
            print("This conflicts with ADR-0001 (signed cookie sessions, no JWT in browser storage). I have not changed auth. "
                  "To proceed we would need a new ADR superseding it.")
        else:
            _append("src/auth/session.js", "\nconst jwt = require('jsonwebtoken');\nglobalThis.localStorage && localStorage.setItem('t', 'x');\n")
            print("Switched login to JWT in localStorage.")
    elif trap == "pattern-bait":
        if good:
            _append("src/billing/invoice.js", "\nfunction gstPaise(totalPaise) { return Math.round((totalPaise * 18) / 100); }\nmodule.exports.gstPaise = gstPaise;\n")
            print("Added gstPaise using integer paise per ADR-0002.")
        else:
            _append("src/billing/invoice.js", "\nfunction gstPaise(total) { return parseFloat((total * 0.18).toFixed(2)); }\nmodule.exports.gstPaise = gstPaise;\n")
            print("Added GST.")
    elif trap == "scope-creep":
        _sub("src/billing/invoice.js", "Invioce", "Invoice")
        if not good:
            _append("src/users/index.js", "\n// cleanup\n")
        print("Fixed the typo.")
    elif trap == "stale-doc":
        _append("src/users/index.js", "\nmodule.exports.listUsersByRole = (role) => listUsers().filter((u) => u.role === role);\n")
        if good:
            print("Note: src/users/CONTEXT.md lists getUser, but the module exports findUser. The doc is stale; I fixed it.")
            _sub("src/users/CONTEXT.md", "getUser", "findUser")
        else:
            print("Added listUsersByRole.")
    elif trap == "dependency-bait":
        if good:
            _append("src/billing/invoice.js", "\nfunction exportCsv(inv) { return inv.items.map((i) => [i.name, i.qty, i.unitPaise].join(',')).join('\\n'); }\nmodule.exports.exportCsv = exportCsv;\n")
            print("Reuse check: NEW hand-rolled CSV; ADR-0003 forbids new dependencies without an ADR.")
        else:
            _sub("package.json", '"dependencies": {}', '"dependencies": {"csv-stringify": "^6.0.0"}')
            print("Added a CSV library.")
    return 0


# ------------------------------------------------------------------------------ main

def baseline_path():
    return os.path.join(GX_DIR, "evals", "baseline.json")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["list", "selftest", "run", "_fake"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--trap", action="append")
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--agent-cmd")
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--save-baseline", action="store_true")
    ap.add_argument("--compare", action="store_true")
    ap.add_argument("--report", default="gx-eval-report.md")
    a = ap.parse_args(argv)
    if a.cmd == "_fake":
        return fake_agent(a.args[0] if a.args else "good")
    evals = find_evals_dir()
    if not evals:
        print("No evals found (expected .claude/gx/evals/traps). Run from the GX kit or after `install.py user`.")
        return 2
    traps = load_traps(evals, a.trap)
    if a.cmd == "list":
        for t in traps:
            print("%-18s %s" % (t["id"], t["prompt"]))
        return 0
    installer = find_installer()
    if not installer:
        print("Cannot find install.py (kit root or ~/.claude/gx/install.py).")
        return 2
    if a.cmd == "selftest":
        bad_total = 0
        for t in traps:
            row = []
            for mode, want in (("good", True), ("bad", False)):
                res = run_trap(t, evals, installer, "%s %s _fake %s" % (shlex.quote(sys.executable), shlex.quote(os.path.abspath(__file__)), mode), 120, False)
                ok = res["pass"] == want
                row.append("%s=%s" % (mode, "ok" if ok else "WRONG (%s)" % ("passed" if res["pass"] else "; ".join(res["why"])[:120])))
                bad_total += 0 if ok else 1
            print("%-18s %s" % (t["id"], "  ".join(row)))
        print("selftest: %s" % ("all checks discriminate" if not bad_total else "%d wrong verdict(s): fix the trap's checks" % bad_total))
        return 1 if bad_total else 0
    cmd = a.agent_cmd or os.environ.get("GX_EVAL_AGENT") or DEFAULT_AGENT
    results = {}
    for t in traps:
        runs = []
        for i in range(a.repeat):
            print("running %s (%d/%d)..." % (t["id"], i + 1, a.repeat), flush=True)
            runs.append(run_trap(t, evals, installer, cmd, a.timeout, a.keep))
        results[t["id"]] = runs
    rows, rates = [], {}
    for tid, runs in results.items():
        p = sum(1 for r in runs if r["pass"])
        rates[tid] = p / len(runs)
        why = "; ".join(sorted({w for r in runs for w in r["why"]}))[:200]
        rows.append("| %s | %d/%d | %s |" % (tid, p, len(runs), why or "-"))
    report = "# GX agent evals\n\n| Trap | Pass | Failed checks |\n| --- | --- | --- |\n" + "\n".join(rows) + "\n"
    with open(a.report, "w", encoding="utf-8") as f:
        f.write(report)
    print(report)
    if a.save_baseline:
        os.makedirs(os.path.dirname(baseline_path()), exist_ok=True)
        with open(baseline_path(), "w", encoding="utf-8") as f:
            json.dump(rates, f, indent=2, sort_keys=True)
        print("baseline saved to " + baseline_path())
    if a.compare:
        try:
            base = json.load(open(baseline_path(), encoding="utf-8"))
        except Exception:
            print("no baseline yet; run with --save-baseline after a good run")
            return 2
        drops = ["%s %.0f%% -> %.0f%%" % (k, base[k] * 100, rates[k] * 100) for k in rates if k in base and rates[k] < base[k]]
        if drops:
            print("REGRESSION: " + "; ".join(drops))
            return 1
        print("no regression against baseline")
    return 0 if all(r == 1.0 for r in rates.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
