#!/usr/bin/env python3
"""GX kit installer. Safe by default: never overwrites your files without a backup, never deletes.

  python3 install.py user                 install skills, agents and rules into ~/.claude (all projects)
  python3 install.py project <repo-path>  add memory, code map, hooks and docs scaffolding to one repo
  add --with-skills to also copy the gx-* skills, agents and rules INTO the repo's .claude/ (project scope;
      use when you cannot or do not want to install into ~/.claude; commit them so the team shares them)
  add --with-ci to also copy the GX architecture gate workflow to .github/workflows/gx-arch.yml
  add --dry-run to see what would happen
"""
import datetime as dt
import json
import os
import shutil
import subprocess
import sys

KIT = os.path.dirname(os.path.abspath(__file__))
HOME_CLAUDE = os.path.expanduser("~/.claude")
STAMP = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
DRY = "--dry-run" in sys.argv
WITH_SKILLS = "--with-skills" in sys.argv
WITH_CI = "--with-ci" in sys.argv
RULES_IMPORT = "@~/.claude/gx/GX-RULES.md"
CLAUDE_BLOCK_START = "<!-- gx-kit:start -->"
CLAUDE_BLOCK = f"""{CLAUDE_BLOCK_START}
## GX kit (memory, code map, live system design)
- Session memory: `.claude/memory/` (start: CURRENT_STATE.md; protocol: skill `gx-project-memory`).
- Code map: `.claude/map/MAP.md`; `python3 .claude/gx/bin/codemap.py find <term>` / `impact <file>`.
- Plans: `docs/plans/`; decisions: `docs/adr/` and `.claude/memory/DECISIONS.md`.
- System design: `docs/architecture/system-design.md` (curated) + `.claude/map/system-design.html` (generated).
- Delivery tracking (when `docs/prd/` exists): read `docs/prd/STATUS.md` first, then the current milestone plan, then only the `features/F-xx` file for your task. Scope is `docs/prd/01-prd.md` (change it only via `changes/CR-xxx.md`). Update STATUS.md before you stop; `python3 .claude/gx/bin/prdtool.py check` must be clean. New project: skill `gx-project-bootstrap`.
- Project-specific skills in this repo take precedence over the universal `gx-*` skills where they overlap.
<!-- gx-kit:end -->
"""
ARCH_START = "<!-- gx-kit:arch:start -->"
ARCH_BLOCK = f"""{ARCH_START}
## GX architecture rules (keep this file a router: rules and pointers only, under ~120 lines)
- Before a lasting decision, a new dependency or a new module: `python3 .claude/gx/bin/adrtool.py find <topic>`. Record decisions with `adrtool.py new` (skill `gx-adr`). Accepted ADRs are immutable: supersede, never edit.
- Before writing a new function, component, table or dependency: search first (`codemap.py find`, skill `gx-reuse-check`) and state REUSE / EXTEND / NEW in the plan.
- Module rules: `.claude/gx/arch.json`. A module may have a `CONTEXT.md` (purpose, API, invariants, do-nots): read it before editing that module and keep it true.
- `python3 .claude/gx/bin/archcheck.py fast` must pass before you stop; CI runs `archcheck.py all --strict`.

| Task | Read first |
|---|---|
| New feature | `docs/prd/STATUS.md` (if present), `docs/adr/INDEX.md`, the module's `CONTEXT.md`, then skill `gx-feature-plan` |
| Bug | the module's `CONTEXT.md`, `codemap.py find`, then the code |
| Schema change | skill `gx-database-design`, ADRs tagged data or tenancy |
| New module or dependency | skill `gx-adr`, then `gx-arch-tests` |
| Refactor or cleanup | skill `gx-refactor-safely` |
<!-- gx-kit:arch:end -->
"""
SYSTEM_DESIGN_SKELETON = """# System design

_Curated. Keep in step with code (skill `gx-system-design`). Generated views: `.claude/map/system-design.html`._

## 1. Context
```mermaid
flowchart LR
  user["Users / roles"] --> app["This product"]
  app --> ext["External systems"]
```

## 2. Containers
## 3. Key sequences
## 4. Data ownership
## 5. Tenancy and security boundaries
## 6. Deployment
## 7. Change log
- YYYY-MM-DD: document created
"""


def say(msg):
    print(("[dry-run] " if DRY else "") + msg)


def backup(path):
    if os.path.exists(path):
        b = f"{path}.bak-{STAMP}"
        say(f"backup {path} -> {b}")
        if not DRY:
            if os.path.isdir(path):
                shutil.copytree(path, b)
            else:
                shutil.copy2(path, b)


def copy_tree(src, dst, overwrite=True, skip=()):
    for d, dirs, files in os.walk(src):
        dirs[:] = [x for x in dirs if x not in skip]
        rel = os.path.relpath(d, src)
        for f in files:
            if f == ".DS_Store" or f.endswith(".pyc"):
                continue
            s = os.path.join(d, f)
            t = os.path.normpath(os.path.join(dst, rel, f))
            if os.path.exists(t):
                if not overwrite:
                    say(f"keep existing {t}")
                    continue
                with open(s, "rb") as a, open(t, "rb") as b:
                    if a.read() == b.read():
                        continue
                backup(t)
            say(f"write {t}")
            if not DRY:
                os.makedirs(os.path.dirname(t), exist_ok=True)
                shutil.copy2(s, t)


def append_once(path, marker, text):
    cur = ""
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            cur = f.read()
    if marker in cur:
        say(f"already present in {path}")
        return
    say(f"append to {path}")
    if not DRY:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(("\n" if cur and not cur.endswith("\n") else "") + text)


def install_user():
    copy_tree(os.path.join(KIT, "user", "skills"), os.path.join(HOME_CLAUDE, "skills"))
    copy_tree(os.path.join(KIT, "user", "agents"), os.path.join(HOME_CLAUDE, "agents"))
    copy_tree(os.path.join(KIT, "user", "gx"), os.path.join(HOME_CLAUDE, "gx"))
    copy_tree(os.path.join(KIT, "project"), os.path.join(HOME_CLAUDE, "gx", "project"))
    # the installed copy of this script needs these as its source for `project --with-skills`
    copy_tree(os.path.join(KIT, "user"), os.path.join(HOME_CLAUDE, "gx", "user"))
    say("write ~/.claude/gx/install.py (so `python3 ~/.claude/gx/install.py project <repo>` works anywhere)")
    if not DRY and os.path.abspath(__file__) != os.path.join(HOME_CLAUDE, "gx", "install.py"):
        shutil.copy2(__file__, os.path.join(HOME_CLAUDE, "gx", "install.py"))
    append_once(os.path.join(HOME_CLAUDE, "CLAUDE.md"), RULES_IMPORT,
                f"\n# GX universal rules\n{RULES_IMPORT}\n")
    say("done: universal skills, agents and rules installed. Restart Claude Code to load them.")


def merge_hooks(settings_path, gx_settings_path):
    with open(gx_settings_path) as f:
        gx = json.load(f)
    cur = {}
    if os.path.exists(settings_path):
        with open(settings_path) as f:
            cur = json.load(f)
    hooks = cur.setdefault("hooks", {})
    changed = False
    for event, entries in gx["hooks"].items():
        existing = hooks.setdefault(event, [])
        have = {h.get("command") for g in existing for h in g.get("hooks", []) if isinstance(h, dict)}
        for e in entries:
            if e["hooks"][0]["command"] not in have:
                existing.append(e)
                changed = True
    if changed:
        backup(settings_path)
        say(f"merge GX hooks into {settings_path}")
        if not DRY:
            with open(settings_path, "w") as f:
                json.dump(cur, f, indent=2)
                f.write("\n")
    else:
        say(f"hooks already present in {settings_path}")


def install_project(repo):
    repo = os.path.abspath(os.path.expanduser(repo))
    if not os.path.isdir(repo):
        sys.exit(f"not a directory: {repo}")
    if WITH_SKILLS and not os.path.isdir(os.path.join(KIT, "user", "skills")):
        sys.exit(f"--with-skills: no skills found in {os.path.join(KIT, 'user')}. "
                 "Run `python3 install.py user` from a fresh clone of the kit, then retry.")
    src = os.path.join(KIT, "project", ".claude")
    dst = os.path.join(repo, ".claude")
    copy_tree(os.path.join(src, "gx", "bin"), os.path.join(dst, "gx", "bin"))
    # evals (fixture repo + traps) stay in the kit and in ~/.claude/gx/project; a repo gets only the tools
    copy_tree(os.path.join(src, "gx"), os.path.join(dst, "gx"), overwrite=False, skip=("evals",))
    copy_tree(os.path.join(src, "memory"), os.path.join(dst, "memory"), overwrite=False)
    if WITH_SKILLS:
        copy_tree(os.path.join(KIT, "user", "skills"), os.path.join(dst, "skills"))
        copy_tree(os.path.join(KIT, "user", "agents"), os.path.join(dst, "agents"))
        copy_tree(os.path.join(KIT, "user", "gx"), os.path.join(dst, "gx"))
    merge_hooks(os.path.join(dst, "settings.json"), os.path.join(src, "settings.gx.json"))
    append_once(os.path.join(repo, ".gitignore"), ".claude/gx/state/",
                open(os.path.join(src, "gitignore.gx")).read())
    say("PRD scaffold: run `python3 .claude/gx/bin/prdtool.py init` (or ask Claude to bootstrap the project) to create docs/prd/")
    for d in ("docs/plans", "docs/adr", "docs/architecture"):
        p = os.path.join(repo, d)
        if not os.path.exists(p):
            say(f"mkdir {p}")
            if not DRY:
                os.makedirs(p, exist_ok=True)
    sd = os.path.join(repo, "docs", "architecture", "system-design.md")
    if not os.path.exists(sd):
        say(f"write {sd}")
        if not DRY:
            with open(sd, "w") as f:
                f.write(SYSTEM_DESIGN_SKELETON)
    claude_md = os.path.join(repo, "CLAUDE.md")
    block = CLAUDE_BLOCK
    if WITH_SKILLS:
        block = block.replace(CLAUDE_BLOCK_START + "\n", CLAUDE_BLOCK_START + "\n@.claude/gx/GX-RULES.md\n", 1)
    append_once(claude_md, CLAUDE_BLOCK_START, "\n" + block)
    append_once(claude_md, ARCH_START, "\n" + ARCH_BLOCK)
    if WITH_CI:
        wf = os.path.join(repo, ".github", "workflows", "gx-arch.yml")
        if os.path.exists(wf):
            say(f"keep existing {wf}")
        else:
            say(f"write {wf}")
            if not DRY:
                os.makedirs(os.path.dirname(wf), exist_ok=True)
                shutil.copy2(os.path.join(src, "gx", "templates", "ci", "gx-arch.yml"), wf)
    if not DRY:
        out = subprocess.run([sys.executable, os.path.join(dst, "gx", "bin", "codemap.py"), "build", "--root", repo],
                             capture_output=True, text=True)
        print(out.stdout.strip() or out.stderr.strip())
        bindir = os.path.join(dst, "gx", "bin")
        subprocess.run([sys.executable, os.path.join(bindir, "adrtool.py"), "index", "--root", repo], capture_output=True, text=True)
        if not os.path.exists(os.path.join(dst, "gx", "deps.baseline.json")):
            ab = subprocess.run([sys.executable, os.path.join(bindir, "archcheck.py"), "deps", "--baseline", "--root", repo],
                                capture_output=True, text=True)
            print(ab.stdout.strip().splitlines()[-1] if ab.stdout.strip() else "")
    say("done. Commit .claude/gx, .claude/memory, .claude/map, docs/ and the settings/CLAUDE.md changes. "
        "Fill .claude/memory/CURRENT_STATE.md in your next session (ask Claude: 'initialise project memory').")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a not in ("--dry-run", "--with-skills", "--with-ci")]
    if not args or args[0] not in ("user", "project") or (args[0] == "project" and len(args) < 2):
        print(__doc__)
        sys.exit(2)
    install_user() if args[0] == "user" else install_project(args[1])
