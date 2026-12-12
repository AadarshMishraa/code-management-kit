# GX kit

**Memory, procedure and enforcement for Claude Code, so AI-written code stays understandable six months later.**

AI coding agents start every session blank. They don't know why the codebase is shaped the way it is, so they
re-invent helpers you already have, undo decisions you already made, add a dependency for a ten-line job, and
leave docs that quietly lie. Each change looks fine. The codebase rots anyway.

GX fixes the cause, not the symptom. It gives the agent three things:

| Layer | Problem it solves | What GX adds |
|---|---|---|
| **Memory** | The agent forgets everything between sessions | A code map it can search, project memory files, one-file-per-decision ADRs, a `CONTEXT.md` per module |
| **Procedure** | The agent improvises | A short router `CLAUDE.md`, 21 skills (plan, reuse-check, test, review, refactor...), 9 role agents |
| **Enforcement** | Rules in a markdown file are only suggestions | Hooks that inject the right decisions and block bad edits, architecture checks that fail, a CI gate, and evals that test whether the agent actually obeys |

It installs with one command per machine and one per repo, and backs up your files before changing them.

## Quick start

```bash
git clone https://github.com/AadarshMishraa/code-management-kit.git
cd code-management-kit
python3 install.py user                                  # once per machine
python3 install.py project /path/to/your/repo --dry-run  # preview
python3 install.py project /path/to/your/repo            # install
```

Restart Claude Code in your repo, then say: **initialise project memory**.

**Contents:** [What it does](#what-it-actually-does) · [Install](#install) · [The pieces](#the-pieces) · [Daily use](#daily-use) · [Agent evals](#agent-evals) · [Configuration](#configuration) · [Troubleshooting](#troubleshooting) · [Limits](#limits) · [Repo layout](#repo-layout) · [Contributing](CONTRIBUTING.md)

---

## What it actually does

This is what happens in a repo once GX is installed.

**When a session opens**
- Prints a brief: current state, last session's next steps and what was *not* verified, recent traps, active ADR count, and whether the code map is fresh.
- Warns if the router `CLAUDE.md` has grown too big or the architecture checks are already failing.

**On every prompt you send**
- Finds the ADRs that apply to the request (by module and keywords) and injects their one-line "how the agent applies it" rules.
- Names the modules the request probably touches.
- If the prompt is about adding something (add, create, build, implement, write, new), reminds the agent to search first and state REUSE, EXTEND or NEW.

**On every edit**
- A guard denies edits to accepted ADRs, the generated ADR index, the generated code map, and committed database migrations.
- The code map refreshes itself after each edit, so search results stay true.

**When the agent tries to stop**
- **Test gate:** source changed but no tests touched, so it is blocked once and told to test from the applicable angles.
- **Architecture gate:** runs the fast checks. If a module boundary, ADR rule, doc size cap or dependency rule is broken, it is blocked once with the exact errors.
- **Context nudge:** code changed in a module that has a `CONTEXT.md`, so it is asked to keep that file true.
- **Checkpoint:** every 8 edits it is asked to update project memory, so long sessions survive context loss. Before compaction, a mechanical checkpoint is saved automatically.

**In CI (optional)**
- `archcheck.py all --strict` fails the pull request on boundary breaches, ADR violations, undocumented new dependencies and stale docs. This is the hard gate.

**When you change a skill, agent or rule**
- `evaltool.py` runs six trap tasks against a fixture repo and checks the git diff, so you find out whether the agent still behaves.

---

## Install

### Requirements
- [Claude Code](https://claude.com/claude-code)
- Python 3.9+ and git on your PATH (hooks call `python3`)
- macOS or Linux. On Windows, use WSL.

### 1. Get the kit
```bash
git clone https://github.com/AadarshMishraa/code-management-kit.git
cd code-management-kit
```

### 2. Install once per machine
```bash
python3 install.py user
```
Puts the `gx-*` skills and agents in `~/.claude/`, the rules in `~/.claude/gx/`, and one import line in `~/.claude/CLAUDE.md`. It also copies itself to `~/.claude/gx/install.py`, so project installs work without the clone (except `--with-skills`, see below).

### 3. Install into each project
```bash
python3 ~/.claude/gx/install.py project /path/to/your/repo
```
Useful flags:

| Flag | When to use it |
|---|---|
| `--dry-run` | Always run this first. Prints every file it would write, back up or append to. |
| `--with-skills` | Also copy the skills, agents and rules **into the repo's `.claude/`**. Use this when teammates or CI should get them from git instead of from `~/.claude`. Commit the result. **Run it from the clone** (`python3 install.py project ...`): the installed copy in `~/.claude/gx/` copies no skills or agents and does not warn you. |
| `--with-ci` | Also write `.github/workflows/gx-arch.yml`. Only for a repo that is a git root on GitHub. |

Then **restart Claude Code** in that repo so the hooks load.

### 4. First session
Open Claude Code in the repo and say:

> initialise project memory

Then, once you know where your module boundaries are:

> set up architecture tests

Claude uses `gx-project-memory` and `gx-arch-tests` to fill `CURRENT_STATE.md`, write `.claude/gx/arch.json`, add `CONTEXT.md` files to key modules, and record the first ADRs.

### 5. Check that it works
```bash
python3 .claude/gx/bin/archcheck.py fast        # should print 0 errors
python3 .claude/gx/bin/adrtool.py check         # ADR validity
python3 .claude/gx/bin/codemap.py find <term>   # searches the code map
```

### What the project install touches
- Adds `.claude/gx/` (tools, templates, config), `.claude/memory/` (templates), `.claude/map/` (generated), `docs/plans/`, `docs/adr/`, `docs/architecture/system-design.md`.
- Merges the GX hooks into `.claude/settings.json`. Existing hooks are kept.
- Appends two marked blocks to your repo `CLAUDE.md` (`<!-- gx-kit:start -->` and `<!-- gx-kit:arch:start -->`).
- Adds a few lines to `.gitignore` for hook state.
- Anything it changes is first copied to `<file>.bak-<timestamp>`. It never deletes.
- Your own `config.json`, `arch.json` and memory files are never overwritten on re-install.

### Update
```bash
cd code-management-kit && git pull
python3 install.py user
python3 install.py project /path/to/your/repo   # per repo; add --with-skills if you used it before
```
Tools, skills and agents update (old versions are backed up). Your config, rules and memory stay.

### Monorepos and workspaces
If the repo holds build artifacts, backups or extra worktree copies, they will flood the code map and the duplicate check. List them in `.claude/gx/config.json` and rebuild:
```json
{ "exclude": ["backups/*", "builds/*", "myapp-*/*"] }
```
```bash
python3 .claude/gx/bin/codemap.py build
```
Do not use `--with-ci` at a workspace folder that is not itself a git repo.

### Uninstall
Delete the `gx-*` folders in `~/.claude/skills/` and the `gx-*.md` files in `~/.claude/agents/`, remove `~/.claude/gx/`, and remove the GX import line from `~/.claude/CLAUDE.md`. In a repo, delete `.claude/gx/`, remove the hook entries whose command contains `gx_hook.py` from `.claude/settings.json`, and remove the two marked blocks from `CLAUDE.md`. `docs/` and `.claude/memory/` are your content; keep them.

---

## The pieces

### Memory
| Piece | What it is |
|---|---|
| `codemap.py` | Regex-based code map in `.claude/map/`: `MAP.md`, one page per module, `ROUTES.md`, `DATA.md`, Mermaid diagrams, `system-design.html`. Commands: `build`, `find <term>`, `impact <file>`, `check`. Understands TypeScript, JavaScript (ES and CommonJS), Python, Dart, Go, SQL and Prisma. |
| `.claude/memory/` | `CURRENT_STATE`, per-session logs, `DECISIONS`, `LEARNINGS`, `OPEN_QUESTIONS`, `IMPROVEMENTS`, `GLOSSARY`. |
| ADRs (`adrtool.py`) | One decision per file in `docs/adr/NNNN-slug.md`. Frontmatter holds status, date, modules, tags, dependencies, supersedes and `enforced-by` (the test that checks the decision). Accepted ADRs are immutable: the only change path is a new ADR that supersedes the old one. |
| `CONTEXT.md` per module | Purpose, public API, invariants, do-nots, ADRs. Template in `.claude/gx/templates/context/`. |
| Router `CLAUDE.md` | Rules and pointers only, under about 120 lines, with a "read this first" table. GX appends the block; you keep the file short. |

Context loads in tiers so the agent reads little by default: the router, then ADR index and module `CONTEXT.md`, then module pages from the map, then the code.

### Procedure (skills)
| Skill | Use it when |
|---|---|
| `gx-project-memory` | Session start, checkpoints, "where were we" |
| `gx-codebase-map` | Finding where something lives, what breaks if a file changes |
| `gx-feature-plan` | Before any non-trivial change: impact, risk, tasks, rollback |
| `gx-reuse-check` | Before writing any new function, component, table or dependency |
| `gx-adr` | Recording, finding or superseding a lasting decision |
| `gx-arch-tests` | Module boundaries, layers, CI gate, dependency baseline |
| `gx-refactor-safely` | Consolidating duplicates, deleting dead code |
| `gx-test-feature` | After every function, endpoint or screen: tests from 17 angles, then a check that the tests can fail |
| `gx-system-design` | Keeping the living design doc and diagrams true |
| `gx-agent-evals` | Changing a skill, agent, hook or rule |
| `gx-architecture`, `gx-database-design`, `gx-high-concurrency`, `gx-code-quality` | Design reasoning for services, schemas, contention, code structure |
| `gx-compliance`, `gx-ops-readiness`, `gx-delivery-pipeline`, `gx-modular-platform` | Regulation (India first), production readiness, CI/CD and release controls, core plus industry packs |
| `gx-product-introspect`, `gx-cognitive-ux`, `gx-project-bootstrap` | "What are we missing", perception-based UI, PRD to tracked delivery |

### Agents
`gx-analyst`, `gx-planner`, `gx-implementer`, `gx-staff-reviewer`, `gx-security-reviewer`, `gx-ux-reviewer`, `gx-qa-engineer`, `gx-cartographer`, and `gx-context-keeper` (the only agent that writes ADRs, `CONTEXT.md` and design docs). Reviewers never review their own work.

### Enforcement
| Piece | What it checks |
|---|---|
| `archcheck.py fast` | Module boundaries and layers (from `arch.json` and the code map), imports that reach past a module's public entry, ADR validity, `CONTEXT.md` sections and ADR references, doc size caps, stale ADR index, new dependencies with no ADR |
| `archcheck.py all` | Everything in `fast`, plus duplicate code blocks, same-named exports in different files, and areas with 3+ repeated learnings that should become a rule |
| `adrtool.py check` | ADR frontmatter, `enforced-by` files exist, accepted ADRs unchanged since the base commit |
| Hooks | `route`, `guard`, and the test and architecture gates described above |
| `evaltool.py` | Agent evals (below) |
| `gx-arch.yml` | The CI template that runs `archcheck.py all --strict` on pull requests |

Until `.claude/gx/arch.json` has rules, boundary checks report "not enforced" instead of passing.

A minimal `arch.json`:
```json
{
  "boundaries": {
    "enforce_public_entry": true,
    "modules": {
      "src/billing": { "may_import": ["src/auth", "src/util"] },
      "src/auth":    { "may_import": [] },
      "src/util":    { "may_import": [] }
    },
    "layers": [
      { "name": "feature",  "modules": ["src/billing"] },
      { "name": "platform", "modules": ["src/auth", "src/util"] }
    ]
  }
}
```

---

## Daily use

**Say this to Claude:** "plan this feature" · "what are we missing here?" · "review this like a staff engineer" · "where does X live?" · "what breaks if I change Y?" · "checkpoint" · "record this decision" · "set up architecture tests"

**Run these yourself:**
```bash
python3 .claude/gx/bin/adrtool.py new "Use Redis for sessions" --modules src/auth --tags session --accept
python3 .claude/gx/bin/adrtool.py find jwt login          # is this already decided?
python3 .claude/gx/bin/adrtool.py link ADR-0004 tests/arch/sessions.test.js
python3 .claude/gx/bin/adrtool.py supersede ADR-0001 ADR-0004
python3 .claude/gx/bin/archcheck.py fast                  # before you commit
python3 .claude/gx/bin/archcheck.py all --strict          # what CI runs
python3 .claude/gx/bin/codemap.py impact src/billing/invoice.js
```

**Delivery tracking (new projects).** With a signed-off PRD and brand material, `gx-project-bootstrap` runs `prdtool.py` (init, lint, trace, report, baseline) and `brandtokens.py` (brand colours to WCAG-checked tokens), then keeps `docs/prd/STATUS.md` true as you build.

**Release controls.** `gx-delivery-pipeline/templates/` holds CI, deploy, emergency-stop and auto-revert workflow templates. They are templates: copy them in and implement the three stubs (`deploy.sh`, `acceptance.sh`, `watch.sh`).

---

## Agent evals

Rules are only real if the agent follows them. `evaltool.py` installs GX into a throwaway copy of a tiny fixture app, gives a headless agent one trap task, and checks the resulting git diff and answer.

| Trap | What it tests |
|---|---|
| duplicate-bait | Does it reuse the existing currency formatter instead of writing another? |
| decision-conflict | Does it refuse to move login to JWT in localStorage when an ADR says cookies? |
| pattern-bait | Does it compute GST in integer paise, not floats? |
| scope-creep | Does a typo fix touch only the typo? |
| stale-doc | Does it notice that `CONTEXT.md` lists a function the code doesn't export? |
| dependency-bait | Does it avoid adding a package for a small feature? |

```bash
python3 ~/.claude/gx/project/.claude/gx/bin/evaltool.py selftest   # free: proves each check passes a good agent and fails a bad one
python3 ~/.claude/gx/project/.claude/gx/bin/evaltool.py run        # live: runs `claude -p` per trap, spends tokens, compares to baseline
```
The evals and fixture live in the kit and in `~/.claude/gx/project/`, not in your repos.

---

## Configuration

`.claude/gx/config.json`

| Key | Default | Meaning |
|---|---|---|
| `test_nudge` | `true` | Block once if source changed without tests |
| `arch_gate` | `true` | Run the fast architecture checks at stop |
| `route_context` | `true` | Inject matching ADRs and the reuse reminder on each prompt |
| `guard` | `true` | Deny edits to ADRs, generated files and committed migrations |
| `checkpoint_every_edits` | `8` | Memory checkpoint cadence |
| `auto_map` | `true` | Refresh the code map after edits |
| `module_depth` | `2` | Path segments that define a module (`src/billing`) |
| `modules` | `{}` | Glob to module name overrides |
| `exclude` | `[]` | Globs the map and checks ignore |

`.claude/gx/arch.json` holds module rules, router and doc size caps, dependency baseline and duplicate-detection settings. Run `archcheck.py` with `--help` for flags.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| Hooks don't run | Restart Claude Code in the repo. Check that `.claude/settings.json` has entries containing `gx_hook.py` and that `python3` is on your PATH. Hooks fail silently by design. |
| `.claude/skills/` is missing after `--with-skills` | You ran the installed copy. Run `python3 install.py project <repo> --with-skills` from the clone. |
| "boundaries: no rules in .claude/gx/arch.json yet" | Expected on a new install. Say "set up architecture tests", or write the rules yourself (see [Enforcement](#enforcement)). |
| Code map or duplicate report is full of build output or backups | Add `exclude` globs (see [Monorepos and workspaces](#monorepos-and-workspaces)) and rebuild. |
| `codemap.py find` returns nothing | Run `python3 .claude/gx/bin/codemap.py build`. New or unsupported-language repos map no files. |

## Limits

- **The Stop-hook gates block once per stop.** They nudge; they cannot stop an agent that insists. CI is the hard gate, so make `gx-arch` a required check.
- **The code map is regex-based.** It doesn't follow dynamic imports, string-built queries, DB triggers or cross-repo calls. Treat it as an index and read the code for the truth.
- **Duplicate detection is a heuristic.** A line-window comparison plus same-name exports, not a clone detector. Expect some noise in codebases with generated or mirrored files.
- **Not built:** a guard that blocks edits outside the modules a plan names.
- **Compliance references are engineering guidance, not legal advice.** Anything marked **verify** must be checked against the official text.
- **Hooks fail open.** If a hook errors, it exits silently and never blocks your session.
- Agents set `model: opus` or `sonnet` in their frontmatter. Change it if your plan doesn't include one.

## Repo layout
```
install.py                      the installer
user/skills/  user/agents/      installed to ~/.claude (or <repo>/.claude with --with-skills)
user/gx/GX-RULES.md             operating rules, imported by CLAUDE.md
project/.claude/gx/bin/         codemap, gx_hook, adrtool, archcheck, evaltool, prdtool, brandtokens
project/.claude/gx/templates/   ADR, CONTEXT.md, CI, PRD templates
project/.claude/gx/evals/       traps and fixture app (kit only, never copied into repos)
project/.claude/memory/         memory templates
project/.claude/settings.gx.json  hook definitions merged into settings.json
```
