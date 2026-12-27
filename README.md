# factory-template

A local software factory for Claude Code: spec → build → parallel reviews → approve →
local merge or escalate. You install it into any repo with one command. It lives only
in that clone and is never committed.

## Use

```bash
git clone https://github.com/Tomeriko96/factory-template.git && cd factory-template
./install --link        # once: puts `factory-init` on PATH (~/.local/bin symlink)

cd /path/to/repo
factory-init            # install (or update) + start `claude --model opus "/factory setup"`
```

Then, in a Claude Code session in that repo (any model and effort: the skill sets its own effort,
the judgement sits in pinned agents):

```text
/factory <feature>              full loop
/factory --light <feature>      small change: code review (+ security/privacy if touched)
/factory --docs <feature>       documentation only: one carry-out step, no reviewers
/factory … --local <feature>    this job merges locally whatever delivery.mode says
/factory issue <nr> [<nr>…]    from one issue (trusted authors only); several = one bundle job;
                                label factory:docs|light|full sets the effort; a bundle issue
                                (label factory:bundle) = one job for it and all its members
/factory next [--yes]           triage ALL open, non-blocked issues of trusted authors: bundles small related
                                ones into one job, picks docs/light/full per job, shows the plan, then starts
                                (without config.issues: the first item of .factory/backlog.md)
/factory approve|rework|resume|requeue|drop|deliver <id>
/factory adopt <pr|mr nr>       patch the merge conflict of a PR/MR made outside the factory
                                (allowed author, same repo): merge the target in, targeted tests, push
/factory pause | unpause        finish running jobs, start nothing new: the queue holds (new jobs only queue);
                                running jobs, syncs, adopt and delivery go on; the board shows PAUSED
/factory status                 or live: .factory/watch [--tmux]   (factory-watch: all repos)
```

## The board

`.factory/watch` is an interactive board in the terminal (plain text in a pipe or with
`--once`, JSON with `--json`). Jobs are grouped by what you need to do: **NEEDS YOU** (the
reason and the command to type), **RUNNING** (which agent runs, review progress, the `heavy`
command in its worktree, for how long), **QUEUED**, **OPEN PRs** (age since opened, CI with
only the failing checks named, mergeability) and a one-line **DONE** count. On terminals
of 140+ columns the sections are columns; narrower, a list of cards.

Keys: `j`/`k` move, `h`/`l` change column, `enter` opens a job (beside the board when
wide: timeline with durations, reviewer × round table, the first line of every agent file,
CI by status, the next command), `a` finished jobs, `/` filter, `c` copies the selected job's
next command (OSC 52, also through tmux), `v` cards or one line per job, `R` this repo or
all repos, `?` help, `q` quit. It only reads; `.factory/job` is the only writer.

`install` keeps a list of the repos it installed into (`~/.local/state/factory/repos`), and
`install --link` also puts `factory-watch` on PATH: one board for all of them, with the repo
in front of each job.

`factory-init --remove` takes it out again. It refuses while a job is not at rest
(`needs-human` counts as unfinished: approve, rework or park it first), stops the servers
`serve` started, removes clean job worktrees (worktrees with uncommitted changes and local
`factory/*` branches are listed, never deleted), and keeps your data (`.factory/config.json`,
`repo.md`, `backlog.md`, `jobs/`, still git-excluded) so a re-install continues where it
was; `factory-init --remove --purge` deletes that data too.
`factory-init --no-setup` installs or updates without starting Claude. `factory-init`
is just a symlink to `./install`, so updating the factory everywhere = `git pull` here
and re-run `factory-init` in each repo.

## Local-only

`install` copies `template/` into the repo and adds these paths to
`.git/info/exclude` (not `.gitignore`, so not even that is committed):

```text
.claude/skills/factory/      SKILL.md (orchestrator, read every /factory turn) + setup.md (/factory setup)
                             + commands/*.md (rarely used commands and reference, read only when needed)
.claude/skills/frontend-design/  vendored from anthropics/skills (Apache-2.0, see NOTICE); every skill
                             directory under template/.claude/skills/ gets its own exclude line, and one
                             the repo tracks itself is left alone
.claude/agents/factory-*.md  triage, spec-writer, acceptance-writer, builder, approver,
                             reviewer-{security,code,ux,ui,audit,privacy,methodology,llm-safety,data-quality}
.factory/                    config.json + repo.md (written by setup), backlog.md, job, shoot, serve,
                             serve-with, heavy, guard, precheck, rereview, watch, ci, forgecheck, VERSION, jobs/, run/,
                             cache/, metrics.jsonl
.claude/settings.local.json  one PreToolUse hook entry (guard), merged into your file if you have one
```

Job worktrees go to `../<repo>-worktrees/<job-id>`, outside the repo. Excluded files
are not checked out there, so nothing from the factory can end up in a job commit.

## Resources

A job is a builder plus up to six reviewers, and several jobs (in several repos) can run on
the same container. Unchecked, that ran at load 20–33 on 8 cores: tests timed out, got
rerun and were reported as flaky, and rounds were spent on load, not on bugs. Four guards:

| Guard | What it does |
|---|---|
| `limits.active_jobs` (default 3) | Jobs of one repo in `spec`/`build`/`review`/`approve` at once. More are `queued` and start in queue order when one leaves those stages. `job requeue <id>` puts a job that is queued or still at `spec` at the end of the queue, its state kept. |
| `limits.active_syncs` (default 2) | A sync of an open PR/MR needs **no** job slot (open MRs waited hours behind jobs that had not started): `job sync` only waits when this many syncs run. A running sync still counts against `active_jobs`, so no new job starts beside it, and `/factory next` runs pending syncs (`job prs`) before it starts anything. |
| `limits.max_syncs` (default 3; 0 or absent = default) | Base merges per job before it goes to `needs-human` ("sync limit reached"). Raise it in a repo where every merge conflicts in a shared file, so open PRs/MRs do not wait hours for a human. |
| `limits.max_rounds` (default 3; 0 or absent = default) | Review rounds per run before the job goes to `needs-human` ("round N is the last of the budget"); a `rework` grants this many more. Read when a job is made and when it is reworked, so a change does not touch a running job's budget. |
| `limits.max_resumes` (default 2; 0 or absent = default) | Respawns of an agent that returned without its output file, before `needs-human`. |
| `.factory/heavy -- <cmd>` | Every test, build, lint and install of every agent goes through it. Each command has a weight (the cores it may use: 3 for Node, browser and build tools, 1 for pytest and the like); the weights running at once on the whole machine (all repos, all sessions) stay within the cores (`cpu_budget`, default = cores), at most `heavy_slots` commands run at once (default max(2, cores − 1)), and the CPU must not be busier than 90%, measured over a second, not from the lagging load average (`load_max` adds a load-average cap). Until v0.19.0 the defaults were max(2, cores/2) slots and 75% of the cores: on a 4-core host six commands waited at 34% CPU, while 3 slots and budget 4 kept the load under 5. A long output prints its first 20 and last 150 lines (`--tail N`, `--full-output`); the whole of it is in the run log. `--timeout SECS` limits the command's own run time; the queue never counts toward it. When the command has exited but a process it left behind still holds the output, heavy waits 5 s (`FACTORY_HEAVY_GRACE`), stops what is left of the command's process group, says so and frees the slot (a process that left the group, with `setsid`, is not waited for, but holds the slot until it ends). It runs at low priority and sets `FACTORY_CPUS` to the weight. `heavy status` shows who holds capacity. |
| `heavy --priority high\|normal\|low` | Default normal (env `FACTORY_HEAVY_PRIORITY`). Waiters are recorded in the lock dir; a waiter only takes a free slot when no waiter of a higher priority, and no older waiter of the same priority, is queued (FIFO within a priority: freed slots drain until a big command fits; a waiter whose pid is gone is ignored). The precheck's full validation and the builder run at high, audits and timing/measurement runs at low. `heavy status` and `.factory/watch` show the priority. |
| `heavy --background` / `heavy wait` | For commands that may outlast a tool call (a queue, a long suite): `--background` returns a ticket at once, `heavy wait <ticket>` blocks up to 9 minutes and prints the result and exit code (124 = call again). Foreground calls give up after 9 minutes with exit 75 and say so, so a queue can no longer eat an agent's tool call. Exit 75 is no result: the agent starts it again with `--background` and waits until it ran (up to 20 minutes in the queue). A reviewer whose required test run still could not run writes `VERDICT: PASS (unverified: tests did not run: <reason>)`: the round goes on, the precheck lists it as an issue, and the approver runs those tests (`VERIFIED: <reviewer>: <command> → <result>` in decision.md) or sends the job back (v0.19.0; in example-app an llm-safety review passed on the diff alone after exit 75, and a code review passed while its vitest run was still queued). |
| `heavy: exit=<n> log=<path>` | The last line of every heavy run and `heavy wait`, also when heavy refuses (exit 75: no room in time, the command did not run) or the command is not found (127). The output is kept in `.factory/run/heavy-run-*.log` for a day. The guard refuses `heavy … | …` without `set -o pipefail` in the same command: a pipe hides the exit code, and a refused build once looked fine and the app was served without it. |
| `heavy --cache -- <cmd>` | A command runs once per commit: a passing run is recorded for the exact tree (clean tree, same command, same worktree, same behaviour-changing env vars such as `CI`/`*_ENV`/`MODE` and `.env*` files; extend with `limits.cache_env`), so the audit replaying the builder's targeted tests and a sync review replaying the sync builder's full validation get an instant `CACHE HIT` (the round's own full validation runs once, after the reviews: `precheck --validate`). Failures, dirty trees and new commits run for real. |
| `.factory/guard` | A `PreToolUse` hook in every factory agent: a test, build, install, lint, type-check or browser command that is not run through `heavy` is refused with the fix in the message, so the limits do not depend on the agent remembering. It looks through `&&`/`;`/pipes, `$(…)`, loops, `bash -c`/`-lc`, wrappers (`env`, `timeout`, `xargs`, …) and runners (`uv run`, `npx`, `pnpm exec`, `python -m`, …), and knows npm-family script names (`test:*`, `typecheck`, `e2e`), `make -C`/`-j`, Python, Node, JVM, .NET, Go, Rust and R (`Rscript -e 'devtools::test()'`, `R CMD check`); `--version`/`--help` always pass. It refuses `pkill`/`killall` (they kill by name or pattern, also other sessions' processes; kill by PID, `heavy cancel <ticket>` or `serve stop <port>`). It also refuses `git stash` (except `list`/`show`): one clone has one stash stack for all its worktrees, so parallel jobs swapped each other's changes; the message points to a detached base worktree instead. Needs a trusted workspace (Claude Code runs project-agent hooks only after the trust dialog, in bypass mode too); `limits.guard: false` turns it off. `install` also adds a `--subagents-only` variant to `.claude/settings.local.json`, so ad-hoc `general-purpose` subagents are covered while your own session stays unrestricted. |
| `limits.open_prs` (default 5) | Jobs at `pr-open` before new ones wait: every merge makes the other open PRs conflict, and CI is the slow part (median 3-14 h from PR to merge). `watch` and `status` show open PRs, the oldest and failing pipelines; the factory retries a pipeline only once, and only one that failed on infrastructure (see **Infra failures in CI**). `watch` shows one live CI/CD line per `pr-open` job (stages/jobs via `.factory/ci`, GitHub Actions + GitLab CI); `watch <id>` shows the full table, `--no-ci` hides it. |
| `limits.stall_after_min` (default 15; 0 = off) | `watch` marks an unfinished job `STALLED` (job, stage, how long) when its stage, job files and worktree (commits, uncommitted files) have not changed for this long, no `.factory/heavy` (running or queued) is in its worktree, no `.factory/ci wait` runs for it, CI is not running, and no agent counts as running. There is no live signal for an agent, so one whose file is missing counts as running until `respawn_after_min`: a dead agent shows after 45 minutes, a finished one that nobody followed up after 15. |
| `limits.respawn_after_min` (default 45) | A pending agent whose file is missing counts as still running for this many minutes: `job next` prints `WAIT: <agent> still running (spawned <n>m ago)` and spends no resume; `job next <id> --respawn` when it did return without its file. `job show <id>` looks without side effects. |
| `heavy gate` | The orchestrator waits (max 10 min, then continues with a warning) while the CPU is above 90% before it spawns a spec-writer, builder or review wave. |

Defaults need no configuration; override with `limits` in `config.json`
(`active_jobs`, `open_prs`, `heavy_slots`, `cpu_budget`, `cpu_max`, `load_max`) or the env
vars `FACTORY_HEAVY_SLOTS`, `FACTORY_CPU_BUDGET`, `FACTORY_CPU_MAX`, `FACTORY_LOAD_MAX`,
`FACTORY_LOCK_DIR`. `.factory/watch` shows CPU, the `heavy` cores in use and active jobs
against the cap. The audit also has bounds: at most 3 mutation checks (only for criteria that add
behaviour), a suspect file at most twice, base comparisons only for the claim concerned, about 30 tool calls in total.

## Less work per job

- **Docs mode:** `/factory --docs` has no spec-writer, reviewers or approver. A sonnet builder
  makes the change and writes the PR text; `.factory/precheck` checks mechanically that the
  diff only touches documentation (`limits.docs_globs`), has no secrets and is small. If it
  touches anything else the job continues as `--light`.
- **Reviewers only for what the diff touches:** `.factory/job reviewers` keeps from
  `config.reviewers` only those whose paths changed and prints why each was chosen or
  skipped. `code` and `audit` always; `security` for any code change outside tests/docs
  (and always for CI, dependencies, containers, schema, auth); `ux`/`ui` only when the diff
  matches the repo's "UI paths" (they start a server and a browser per round, and gave
  `CHANGES` in 0 of 65 reviews; in round 2+ only if they objected or UI files changed);
  `llm-safety` only for prompt/agent/LLM paths; `data-quality` only for pipelines, ETL, SQL and
  data files; `privacy` only for its paths (fallback: `delivery.auto_merge_never`, then file names
  that handle personal data such as `*user*`, `*student*`, `*/auth/*`); a tests/docs-only diff gets
  `code` + `audit`. These specialists also sit out round 2+ unless their paths changed since the
  last round (or they objected), and a change of one or two lines in their paths
  (`limits.review_min_lines`, default 3, `0` = off; ux/ui only when named; prompt text always counts):
  on one day 26 sonnet specialist runs (ui, ux, data-quality, llm-safety, privacy) blocked nothing,
  some for a two-line type fix in a dependency bump; the only blocking findings came from audit
  and security, which stay as they were. Override the
  globs per reviewer with `reviewer_paths` in `config.json`, e.g.
  `{"llm-safety": ["agent/**", "**/prompt*"], "privacy": ["src/students/**"]}`.
- **Targeted tests during the build, the full suite once:** builders and reviewers ran whole
  suites (with coverage) again and again. Now they run only the tests related to the change
  (the test files of the touched modules, a path or `-k`), never with coverage; repo.md's
  Validate commands run once per round, after the reviews, in the precheck step
  (`.factory/precheck --validate`, through `heavy --cache`, result in `round-N/validate.md`).
  A failing full run sends the job into the next build round with that file as a blocking
  finding. Coverage is left to CI, so keep coverage flags out of Validate.
- **Cheaper approver:** it was MERGE 37 times out of 37. `precheck` does the mechanical part
  (all PASS, audit table has no ❌/⏭️, no secrets or factory files, diff size); the approver
  now runs on sonnet to judge and write the PR body, and gets opus only when the precheck
  reports issues or it is round 2+.
- **Already done?** Before a job from an issue starts, the factory looks for an open PR/MR,
  a branch or a base commit for that issue (`--force` overrides), and the spec-writer
  can answer `SPEC: ALREADY-DONE`. Two earlier jobs ran for hours before the base turned out
  to contain the same fix.
- **Round 2+ re-runs only what is needed:** two thirds of the later-round reviews came from
  reviewers who had already passed. `.factory/rereview` picks the set: reviewers that gave
  `CHANGES`, plus `audit` and `code`; everyone again only if the builder changed something
  beyond what the findings pointed at. The others keep their earlier PASS (the precheck
  reads each reviewer's latest verdict).
- **The audit is the pace-setter** (median 11 min against 1-2 for the other reviewers), so it
  has a call budget, starts from the builder's targeted runs (cache hits; the full suite is
  not its job, it runs once after the reviews), installs nothing in temporary
  worktrees, and marks what it cannot measure in time as ⏭️ instead of digging on.
- **Cheap orchestrator:** the skill sets `effort: medium` for its own turns (it was producing
  650-970 output tokens per turn, almost all reasoning, for a bookkeeping role), so your session may
  stay on any model and effort. It reports one line per event, and after about 10 delivered jobs it tells you to `/clear` and
  continue with `/factory status` (state is on disk). It never spawns `general-purpose`
  agents to run tests.
- **Few screenshots:** ux/ui take at most 6 paths at 2 widths, light only unless colours
  changed; `shoot` refuses more than 12 shots per call.
- **Light ui/ux reviews by default:** on a 4-thread laptop the ui review took a median 90 min and
  ux 51 min, and they passed 4 of 4 times. They still run only when the diff touches UI paths,
  and then in a light form: one screenshot per changed page/route at 1280 and 375, console
  errors and an axe-core check (`shoot --axe`, WCAG A/AA, bundled, no network), no exploratory
  browsing, through `heavy --priority low`, on sonnet at medium effort. The full exploratory
  review (flows from the spec, keyboard walk-through) only in a `full` job that adds a new
  page/route (`ui_page_globs`) or whose spec.md has a `UI review: full` line. The prompt says
  `UI review: light|full (why)`; `"ui_review": "light"|"full"` in config.json forces one form,
  `.factory/job set <id> ui_review light|full|auto` sets it for one job.
- **No size limits as acceptance criteria:** "diff under N lines" is guidance, never blocking.

## Shared dependencies per worktree

Every job worktree used to run `npm ci` / `uv sync` from scratch. With `worktree_seed` (default
`true`) `.factory/job` seeds a new worktree: for every tracked `package-lock.json` /
`npm-shrinkwrap.json` (→ `node_modules`) and `uv.lock` (→ `.venv`) that is byte-identical to the
main checkout's, it copies the main checkout's folder next to it with `cp -al` (hardlinks; a plain
`cp -a` across filesystems; never a symlink). A lockfile that differs: nothing, the normal install
runs. The builder's prompt says `Dependencies seeded: …` (run the fast install, never `npm ci`,
never edit a file inside them in place).

Hardlinks are only safe when the tools replace files instead of writing into them, so this was
measured (npm 11.19, uv 0.13 on Linux, 2026-11): after `cp -al`, installing a newer
version, uninstalling a package, `npm install` and `npm ci` in the copy left every file of the
original byte-identical, **except** `node_modules/.package-lock.json`, which npm rewrites in place.
So top-level dot entries of a seeded folder are real copies, never links, and caches (`.cache`,
`.vite`, …) are left out. uv installs by hardlinking from its own cache and never writes into an
installed file (Python's `.pyc` writes are atomic renames too); but a venv holds absolute paths to
itself and to the project (script shebangs, `activate`, editable `.pth` and finder files,
`direct_url.json`), so those files are rewritten for the worktree as new files: without that the
worktree's `pytest` ran the main checkout's interpreter and imported the main checkout's code.
After a dependency change in the copy, `uv sync` there left the original venv unchanged.
pnpm and yarn are not seeded (not verified). Switch it off with `"worktree_seed": false`.

## Routing and metrics

Every spawn block that `.factory/job` prints carries `MODEL:` and `EFFORT:`; the orchestrator
passes them as the Agent tool's `model` and `effort`. Defaults sit in the agents'
frontmatter: the reviewers that almost always pass (31 of 32 reviews on a measured day) run on
sonnet at medium: code, security, llm-safety, privacy, data-quality, methodology, ux and ui, like
the spec-writer, acceptance-writer and approver; the audit reviewer stays on opus at high, the
builder on sonnet at high in `full`, medium in `light` and low in `docs` jobs (opus only for a
foundation: `routing.agents.factory-builder.model`, or the ladder below). One safeguard:
when the diff reaches a floor class (CI/pipeline config, dependencies, containers, schema or
migrations, auth, `auto_merge_never`) or a secrets-handling path (`*secret*`, `*credential*`,
`*token*`, …; extend with `routing.security_floor_globs`), security runs on opus at high
(`routing.security_floor`, `false` = off) and the spawn shows `FLOOR: opus/high (why)`. The approver stays on sonnet unless the precheck found issues or it is
round 2+ (then opus).

**Escalation ladder.** A round with blocking reviews, a failed full validation or an
approver REWORK raises the next builder one step: effort first, then sonnet → opus, up to
opus/xhigh (a `full` builder goes sonnet/high → sonnet/xhigh → opus/xhigh). A `BUILD: BLOCKED` is retried once in the same round one step up (the old file
stays as `round-N/build-blocked-1.md`); at the cap or on a second block the job goes to
`needs-human` as before. The spawn shows `ESCALATED: +k steps (why)`. Configure it in
`config.json`:

```json
"routing": {
  "agents": { "factory-builder": { "effort": { "light": "low" } }, "factory-reviewer-ux": { "model": "sonnet" } },
  "cap": { "model": "opus", "effort": "xhigh" },
  "security_floor": { "model": "opus", "effort": "high" },
  "security_floor_globs": ["src/keys/**"],
  "escalate": true,
  "blocked_retries": 1
}
```

If a session's Agent tool has no `effort` parameter, only the frontmatter effort applies;
the model step of the ladder works either way.

**Metrics.** `.factory/job` appends one JSON line to `.factory/metrics.jsonl` per agent spawn
(job, mode, round, agent, model, effort, escalation, resume) and per verdict it reads
(verdict, seconds from the first spawn to the file, resumes, first-round pass), plus one
line per finished review wave. `.factory/job report` (or `/factory status report`) prints
per role the runs, first-pass yield (the builder's: round 1 passed every review), median
duration and verdict mix, and per job mode the agent runs per job; `--json` for the
numbers.

## Hidden acceptance tests

`factory-acceptance-writer` (sonnet) runs after the spec and before round 1 and writes tests
from spec.md's numbered acceptance criteria only, through public surfaces, into the job
folder (`acceptance/` and `acceptance.md` with a `Run:` command), never the worktree. The
builder is not told about them and is instructed not to look. Every round the audit
reviewer copies them into the worktree, runs them through `heavy`, removes them in the
same call and reports one row per criterion: a behaviour failure is blocking; a test whose
assumption was wrong (a route, field, role or representation the criterion does not name)
is `⚠️ TEST: <why> · criterion verified by <evidence>` when the audit verified the criterion
itself, which does not hold auto-merge. The audit writes those wrong assumptions to the job's
`acceptance-notes.md`, and the writer reads the notes of earlier jobs and asserts only the
behaviour a criterion names (it skips a criterion with a note rather than invent a detail).
`acceptance_tests` in config.json:
missing = `full` jobs only, `true` = `full` and `light`, `false` = off.

## Skills and engineering discipline

- **frontend-design** (anthropics/skills, vendored unchanged) is the builder's design
  reference for new UI, below the repo's own design system. It is not preloaded (that cost
  tokens on every non-UI build): `job next` adds a `UI work:` line to the builder's prompt
  when the diff or spec.md names a UI path (the rule that starts the ux/ui reviewers), and
  the builder reads its `SKILL.md` then. spec.md is the
  brief; the builder never asks the user for design input.
- **UI bug classes** (`commands/ui-bug-classes.md`): one shared list of bugs that a happy-path screenshot misses (white page after an early return before a hook, double submit, silent network errors, stale service-worker assets, touch targets under 44 px, sheets behind the on-screen keyboard, a "saved" message while nothing was saved). The builder reads it on UI work and avoids each class that applies; the ux and ui reviewers check each one that applies to the diff (a hit the diff causes is `[blocking]`).
- **House style** (optional, no default): `"house_style": {"skills": ["<skill>"]}` in
  config.json, set by whoever runs the factory. The builder and the ux/ui reviewers then
  get a `House style:` line and load those skills; they win over frontend-design.
- **Language** (optional, default `en`): `"language": "nl"` in config.json. The text the agents write on
  the forge (issues, PR/MR titles and bodies, comments, status lines) uses it; each agent prompt gets a
  `Language:` line. Commits keep the repo's convention, factory files stay English. A value that is not
  a language tag counts as `en`.
- **Distilled from obra/superpowers** (MIT), in our own words: the builder writes a
  regression test it saw fail on the unfixed code (through `heavy`), claims nothing without
  fresh command output, finds the root cause before fixing, questions the approach after 3
  failed fixes, replaces sleeps by condition-based waiting, and in rework rounds checks each
  finding against the code and disputes wrong ones with evidence. The audit checks the
  red-green evidence; the code and audit reviewers check test quality (no tests of mock
  behaviour, no test-only code in production).
- **Ideas from Anthropic's public collections, our own code** (Apache-2.0 sources, nothing copied,
  nothing installed or loaded from a marketplace at runtime, so an upstream change or a prompt
  injection there cannot reach a job): `.factory/serve-with` (idea: webapp-testing's server
  helper) and the code reviewer's "Silent failures" checklist (idea: pr-review-toolkit's
  silent-failure-hunter).
- **Optional skills**, used only when the session has them: `gate` (a red SonarCloud/CodeQL
  gate), `check-style` (code reviewer), `write-issue` (issues the orchestrator opens).

`NOTICE` lists the sources with their licences and URLs.

## Delivery

After the approver says MERGE, `config.delivery.mode` decides:

| Mode | What happens | End stage |
|---|---|---|
| `local` | `git merge --no-ff` into the base branch, in this clone | `merged` |
| `push` | push `factory/<id>` to the remote | `pushed` |
| `pr` (recommended) | push + open a PR/MR (draft by default; `delivery.draft`) with the approver's body: summary, verified acceptance criteria, validation, leftovers, `Closes #<nr>` (or `Refs #<nr>` for mirrored repos, `issues.link`) | `pr-open` |

The factory only ever pushes `factory/*` branches: never the base branch, never
`--force`. It never merges, approves or closes a PR/MR. The one exception is opt-in:
with `delivery.draft: false` and `delivery.auto_merge: true` it switches on the forge's
auto-merge after opening the PR/MR (GitLab: merge when pipeline succeeds; GitHub: `gh pr
merge --auto`), so the forge merges once its own checks pass. It never merges directly.

`auto_merge` is the switch; `.factory/job` is the gate. Every delivery prints `AUTO-MERGE: yes`
or `AUTO-MERGE: no (<reasons>)`, and `no` means a ready PR/MR that a human merges (and auto-merge
switched off if a rework had left it on). `yes` needs all of: an approver `MERGE` (or a clean
`--docs` precheck, never `/factory approve`); precheck without issues and without an audit
deviation (⚠️; a reviewer may mark an item `⚠️ ENV: <cause, measured load>` when it deviates only
because of the environment, e.g. a timing check that was slow at load 10 on 4 cores and passes
alone; or `⚠️ TEST: <why the test is wrong> · criterion verified by <evidence>` when a hidden
acceptance test failed on a wrong guess about the app's surface and the audit verified the
criterion with its own evidence: neither blocks, any other ⚠️ does, as does either marker without
its evidence); no file in CI/pipeline config, dependencies/lockfiles, containers/deploy config,
schema/migrations or auth, nor in `delivery.auto_merge_never` (your globs, e.g. personal-data
paths); no `HOLD: <reason>` line from the approver (breaking change, public API, user-visible
behaviour); and no sync in which an agent resolved conflicts (one reviewer checked it: a human merges that;
a sync that merged the base cleanly and passes the validation does not block, and the factory
switches auto-merge back on after its push).

**Audit deviations the approver accepts** (v0.19.0): a ⚠️ or ⏭️ row of the audit table that the
approver re-measured or judged acceptable gets one line `ACCEPTED: audit row <n>: <reason>` in
decision.md. The precheck, re-run at delivery as for a `Docs: not needed` waiver, then counts the row
as confirmed (a note, no issue, no deviation), and the PR/MR quotes the line under `## Audit
deviations accepted by the approver`. A row without the line still blocks, and a ❌ row is never
accepted (REWORK). In example-app jobs 009 and 019 the approver accepted the deviation in prose
and the orchestrator had to switch auto-merge on by hand.

**The diff base** (v0.19.0): every diff the factory uses for holds, `docs.rules`, reviewer scopes,
the security floor and UI work starts at the newer of the job branch's merge bases with the local
base and with `<remote>/<base>`, fetched first (`git fetch <remote> <base>`, 60 s at most;
`FACTORY_NO_FETCH=1` skips it). The local `main` lags the forge after merges there; once a sync had
merged `origin/main` into the job branch, `main...branch` counted the other MRs' CI config and docs
as this job's and held it. When the two differ, the agents' paths block carries a `Diff base: <sha>`
line to diff from.

**Auto-merge for held jobs** (`"delivery": {"auto_merge_held": true}`, default `false`): for a repo
whose owner wants auto-merge on every PR/MR. The precheck still names each hold
(`AUTO-MERGE: held: <reasons>`, the approver's `HOLD:` lines too), but delivery prints
`AUTO-MERGE: yes (held: <reasons>; delivery.auto_merge_held overrides the hold)` and switches
auto-merge on anyway. The reasons go into the PR/MR description under `## Auto-merge hold overridden`.
On GitHub: `gh pr merge <nr> --auto --merge --delete-branch` when the repo allows auto-merge, else
`gh pr merge <nr> --merge --delete-branch` once CI passes. It overrides the holds: hold-class files and
`auto_merge_never`, an approver `HOLD:`, an audit deviation, `/factory approve`, and a sync with
resolved conflicts. A precheck issue still blocks: a secret-looking file or content, a failing
validation, an unconfirmed audit row, an unverified review. For a job approved by hand, the gate runs the precheck of its
round first.

**Never before the approver.** The gate refuses a job that is not at `deliver` or `pr-open`, also under
`auto_merge_held`. In example-service, job 006's validation opened MR !124 ready for review while the
job was still at review; the orchestrator saw a ready MR without auto-merge, switched it on, and the
MR merged before the approver ran. Since v0.17.0 the validation's PR/MR is always a draft until
delivery, and `.factory/job may-auto-merge <nr>` answers for anyone who switches auto-merge on by
hand: `AUTO-MERGE: yes` (exit 0) only for a job at `deliver`/`pr-open` that passed the delivery gate,
`no` (exit 1) otherwise, exit 3 for a PR/MR of no factory job. When the forge still merges a job's
PR/MR before its approver (`spec`, `build`, `review`, `approve` without a `MERGE`), `job prs` prints
`MERGED-UNAPPROVED: <id> …` and puts the job at `merged-unapproved`. Its `job next` runs the approver
(opus) as a post-merge review that writes `post-merge.md`: `POST-MERGE: CLEAN`, or `FINDINGS` with one
`## Issue: <title>` section per problem. The script files each section as an issue (`FILED: #N`),
keeps the job's own issues open after findings (`LEFT-OPEN`), closes them after a clean review, and
ends the job as `merged`.

`/factory setup` runs `.factory/forgecheck`: does CI run on a draft
PR/MR (only then does it propose `validate.mode: ci`), and does the forge require checks before a merge (if not,
auto-merge has nothing to wait for and is not switched on).

**Validation on the forge's CI** (`"validate": {"mode": "ci", …}`, set by `/factory setup` when
`forgecheck` finds a pipeline that runs for a pushed job branch or a PR/MR and delivery is `pr`;
default `local`). Every PR/MR's pipeline runs the full suite again on fast runners, so the local
full validation (median 39 min on a 4-thread laptop, plus hours of waiting for a heavy slot)
duplicated it. In `ci` mode `precheck --validate` runs nothing locally: it pushes `factory/<id>`
(never forced), opens the PR/MR when CI only runs on PRs/MRs (`open_pr`; always a draft until
delivery: `validate.draft` is deprecated and ignored, and an open ready PR/MR, e.g. after a rework, is
made a draft again), and waits for that commit's pipeline through `.factory/ci` without holding a heavy
slot (bounded polls, then `VALIDATE: PENDING`; run it again). A failing pipeline becomes
`validate.md` with the failing jobs and the tail of their logs, a blocking finding for the next
round as a local failure would be; no pipeline after `no_pipeline_min` (10), a rejected push or a
forge that keeps failing is `VALIDATE: ERROR` and `needs-human`. Delivery reuses the branch and the
PR/MR (title and body replaced, marked ready when `delivery.draft` is false).
Targeted tests during build and review are unchanged.

**Waiting on CI.** In example-service and example-app, workers posted "waiting on the pipeline"
and then sat idle: nothing woke them. `.factory/ci wait <job-id> [--timeout S]` (default 3600) blocks
until the pipeline or checks of the job's current head SHA finish and prints one line:

| Line | Exit |
|---|---|
| `CI: SUCCESS <id> <sha>: N jobs passed <url>` | 0 |
| `CI: FAILED <id> <sha>: <failed jobs> <url>` | 1 |
| `CI: INFRA (<reason>) <id> <sha>: <failed jobs>` | 1 |
| `CI: MERGED <id> <sha> <url>` (merged meanwhile; it ran `job prs`) | 0 |
| `CI: CLOSED …`, `CI: TIMEOUT …`, `CI: ERROR …` | 1 (2 for an unknown job) |

The skill makes it a rule: whenever the session waits on CI (validation in `ci` mode, after a push, a
sync or an infra retry) it starts `ci wait` as a background command, so the harness wakes it.

**Infra failures in CI.** Some failed jobs say nothing about the change, for example
example-app jobs 1001 and 1002: `916 passed, 94 skipped`, then `ERROR: Job failed: Error in
container build: exit code: 137, reason: 'OOMKilled'`. `.factory/ci` classifies a failed job as
**INFRA** when GitLab's `failure_reason` is a runner/scheduler one, or when its log shows one of these
and no failing test:

| Log | Reason |
|---|---|
| `OOMKilled` | OOMKilled |
| `exit code 137` | exit code 137 |
| `ERROR: Job failed (system failure)`, `runner_system_failure` | runner system failure |
| `scheduler_failure`, `FailedScheduling`, `This job is stuck` | scheduler failure, no runner |
| runner shutdown or lost communication, `No space left on device` | runner lost, runner out of disk |
| `timed out waiting for the condition` (a deploy) | deploy environment timed out |
| a registry/Harbor push error (`quota exceeded`, `denied`, `toomanyrequests`, HTTP 5xx) | registry push error |

With `"ci": {"preview_cleanup_job": "<name>"}` a failed preview deploy counts too: a job matching
`ci.preview_jobs` (default `*preview*`) whose log shows a Helm upgrade failure, a failed pre-upgrade
hook job or `timed out waiting for the condition`. example-service !123 failed that way in a 16 h old
preview namespace (`ci-123-services-example-service`) that still held earlier rounds' state; a fresh
pipeline passed. So before the one retry the factory plays the manual cleanup job of the same
pipeline (or retries it), waits for it, then retries the deploy
(`CI: INFRA (preview deploy failed (…)), preview cleanup <name>: success, retried`). GitLab only.

A pipeline is INFRA only when every failed job is. The factory then retries the failed jobs once
(GitLab: `POST jobs/:id/retry`; GitHub: `gh run rerun <run> --failed`) and reports
`CI: INFRA (<reason>), retried`. In the validation step that is `VALIDATE: PENDING`. If the retry
fails on infrastructure again, the result is `VALIDATE: INFRA <reason>`: `needs-human`, with no rework
round and no escalation. For a `pr-open` job, `.factory/ci` does the same once per failed set of jobs.
A failing test is always a code failure.

**Bot PRs that fail on a secret.** When every open dependency-bot PR fails the same check and that check
needs a repository secret bot runs do not get (a scan token; on GitHub Dependabot reads its own secret
store), the PR/MR sweep treats it as infrastructure (secret access), not a rework: one line to the human
naming the setting to change, no retries, no repeat (`commands/sync.md`).

**Resume after a pause.** In `validate.mode: ci` the PR/MR exists before delivery, while the job
is still at `review`, `build` or `needs-human`. `job prs` used to ask the forge only about
`pr-open` jobs. After a 9-hour pause it reported "0 open MRs" in example-service while !125 and !123
were open: their validations had failed on a preview outage before delivery. One job was at
`needs-human`, the other had started a round-2 build on a green MR. `job prs` (and so
`/factory status` and `/factory sync`) now reads the MR state from the forge for every unfinished job
with a PR/MR, or with a pushed branch that has one, and reports it as
`OPEN: <id> …: job at <stage>, pipeline <state>`. A job whose last validation failed on
infrastructure (`VALIDATE: INFRA`, or an older `VALIDATE: FAIL` whose logs read as infra) and whose
head pipeline is now green for the round's head counts as validated: `RESUME: <id>`. Its
`validate.md` becomes PASS (the old file is kept as `validate-infra.md`) and the job goes back to
`review`. An unbuilt round that the failure started is cancelled and its escalation step undone.
A PR/MR merged on the forge while its job waits at `needs-human`, `queued` or `deliver` marks the
job `merged`; one merged before the approver is `merged-unapproved` (above). In example-service, !123
merged at 15:49 while job 004 stayed `pr-open` until 16:20 and the board said "no longer open → sync".
Now `.factory/ci` (the board's background refresh, `ci wait`) runs `job prs <id>` as soon as it sees a
job's PR/MR merged, which marks it `merged` and closes its issues; a closed-unmerged PR/MR is reported
for the human (`pr-open` → `needs-human`). The board says `merged on the forge → /factory status` or
`closed without merge → human`.

**Closing lines.** The PR/MR description is written by the script (`.factory/precheck --pr-body`
→ `<job>/pr-body.md`): the approver's `## PR` section plus one `Closes #N` line (`issues.link`) for
every issue of the job it does not close yet, the bundle issue and every member included. Only an
issue named only with `Refs #N` (best with `(left: <what>)`) counts as partial: it gets no closing
line and stays open after the merge (`LEFT-OPEN`). Two bundle MRs had gone out with
"Refs …, closed by hand after the merge" and left 8 issues open. `precheck --closes <id> [<file>]`
checks a body. A `Refs #N` without a `left:` note gets a `WARN:` line (in `--pr-body` and `--closes`):
nobody can see what is left, so say it, or close the issue if the PR fixes it. `--strict` (or
`issues.strict_partial: true`) turns the warning into `CLOSES: UNMARKED #N` and exit 1. Notes in
another language count when `issues.left_markers` lists their word (`["rest"]` for `(rest: …)`).

**Leftovers.** Non-blocking findings and follow-ups the spec asked for end up under `## Leftovers` in
`decision.md` and in the PR/MR body. After `job delivered <id> pr-open` the script prints
`LEFTOVERS: <n>` and the items. By default (`issues.leftover_issues: false`) that is all: they are
"not tracked", and the PR/MR body says so. With `issues.leftover_issues: true` it opens one issue per
item (`Refs #<job issues>`, label `issues.leftover_label` when set) and skips an item whose title an open
issue already has, so a repeat run never duplicates.

Once the forge confirms a job's PR/MR is merged, `.factory/job close-issues <id>` (run by
`job prs`) checks each issue of the job and closes the ones the forge left open, with the comment
`Fixed in !N (<sha>)`, or reports the one left open on purpose (`LEFT-OPEN: #N: partial, left: …`)
(`issues.close_on_merge`, default `true`; `false` leaves that to you); it closes no other
issue. This also catches up older merged jobs on `status`/`sync`. Review comments go back in
with `/factory rework <id> "<comments>"`; the next approved round pushes to the same branch,
so the PR/MR updates.

`/factory sync [<id>]` keeps open PRs/MRs mergeable: `.factory/job prs` asks the forge whether each still
merges into the base branch (also at the end of delivery, on every `status` and whenever a
merge is noticed, since each merge can make the other open PRs conflict), and on a
conflict has a sonnet builder merge the base into the job branch (`SYNC: CLEAN` when git
merged without conflicts, `SYNC: RESOLVED` when it resolved them; recorded per sync and
checked with `git merge-tree`) (a merge commit, never a
rebase or force-push), runs the validation, lets the code reviewer check the merge and
pushes. A conflict that needs a decision (the base already fixes the same thing, both
sides change the same behaviour, validation fails) is never resolved by picking a side:
the job goes to `needs-human` with the reason. At most `limits.max_syncs` (default 3) times per job.
`/loop 10m /factory sync` watches continuously.

`/factory adopt <pr|mr nr>` (script: `.factory/job adopt <nr>`): merge conflicts are always
fixed through the factory, also on a PR/MR it did not make (a branch such as `feat/682-…`).
The script reads the PR/MR from the forge (`gh pr view`, `glab api
projects/:id/merge_requests/<iid>`) and refuses one by an author outside
`issues.allowed_authors`, from a fork, or not open. It records a minimal job at `pr-open`
(`"adopted": true`, mode `adopted`): branch = the PR's own source branch (fetched into a local
branch of the same name, never renamed), base = its target branch, `issues` = what the
description closes (`Closes`/`Fixes`/`Resolves #n`), and the PR/MR as the job's delivery, so the
board, the CI line and `/factory sync` work on it. An adopted PR/MR only ever gets the
conflict patch: `job next` asks the forge and, on a conflict, proposes `job sync` at once; the
sync builder merges the target branch in, resolves the conflicts and runs only the tests that
cover the conflicted files (targeted, through `heavy`; no full validation), and the merge is
pushed to the same branch (never force). No spec, acceptance tests, review rounds, approver or
code review of the merge; `rework` and `approve` are refused. The auto-merge rule is the same:
after an agent resolved conflicts a human merges (auto-merge off), a clean merge leaves the
PR/MR's auto-merge setting as it is. A later conflict is patched again (`limits.max_syncs` still
holds); `job drop <id>` forgets the adoption and leaves the PR/MR and its branch alone.
`.factory/job adoptable` lists open PRs/MRs by allowed authors in this repo that have a merge
conflict and no job (`/factory next` and `status` run it; the board shows them as
"adoptable"). They are only adopted on their own with `"adopt_conflicting": true` in
`config.json` (default `false`).

`install` refuses if one of those paths is tracked in the repo, and it verifies
afterwards with `git check-ignore` that git really ignores them.

## Docs stay true

Stale docs mislead users and the factory's own agents. Since v0.18.0 four layers keep them in step
with the code, cheapest first:

| Layer | Where | What |
|---|---|---|
| Spec | `factory-spec-writer` | every spec has a `## Docs impact` section: per change type (config key, CLI command/flag, env var, route, data source, migration, UI text, CI/deploy, a factory or agent rule) the docs that must change, found by grepping the repo for the touched names, each a numbered acceptance criterion ("docs/x.md describes the new flag `--y`"), or `none: <reason>`. The builder meets them; the hidden acceptance tests may check them by grep |
| Precheck | `.factory/precheck`, `docs.rules` in config.json | mechanical and opt-in: `{"docs": {"rules": [{"code": ["src/**/config*.py"], "docs": ["docs/configuratie*.md", "README.md"], "why": "config keys"}]}}`. A diff that touches a rule's `code` globs but none of its `docs` globs is the precheck issue `DOCS: missing update for <why> (<files>)`: auto-merge stays off (also with `auto_merge_held`) and the approver sends it back. A line `Docs: not needed: <reason>` in build.md, decision.md or the PR body passes it (`Docs: not needed (<why>): …` for one rule only); the precheck notes the reason and the PR/MR quotes it. `/factory setup` proposes rules from the repo layout and writes them after your yes |
| Review | `factory-approver`, `factory-reviewer-code` | check the Docs impact criteria and that doc claims the diff touches (commands, flags, paths, defaults) still match the code; findings with `path:line` |
| Discovery | `commands/discovery.md` | when `/factory next` finds nothing, the session checks README/docs claims (commands, make/just targets, flags, env vars, paths, defaults, links) against the code and opens one `docs` issue per stale claim group with the evidence, built with `/factory issue <nr> --docs` |

`tests/config_keys_test.py` keeps the factory's own docs true: every config.json key the
scripts read (followed through the Python AST) must be documented here or in `commands/config.md`.

## Design

- **Generic files + config.** SKILL.md and the agents are identical in every repo.
  What differs per repo is data: `.factory/config.json` (archetype, forge, port base,
  reviewer set, issue mode) and `.factory/repo.md` (setup, validation, dev server,
  conventions). Updating = re-running `factory-init`; config, backlog and jobs are kept.
- **One file per agent.** Each agent writes one markdown file whose first line is the
  verdict. The orchestrator reads only that line, and all state is on disk, so
  `resume` works.
- **State in code, not in the prompt.** `.factory/job` is the only writer of `job.json`:
  a reconciler that reads the agents' files and applies the state machine under a lock
  (job ids, worktrees, rounds and their budget, verdicts, precheck, REWORK, resumes,
  queue and capacity, delivery bookkeeping, cleanup). `job next <id>` prints the next
  action, including the exact agent prompts; the orchestrator spawns, chooses reviewers
  and talks to the forge, and never edits `job.json`. Before this, the orchestrator
  rewrote `job.json` by hand and kept round budgets and capacity in its head, which left
  gaps (unbounded REWORK loops, a queued `--docs` job losing its mode, stale decisions).
- **Reviews stay in the container.** `reviewer-audit` re-measures every claim and
  acceptance criterion (claim → command → measurement table, explicit withdrawals of
  measurement artefacts). ui/ux look at the running app via headless Chromium
  (`.factory/shoot`: screenshots + overflow, a11y and console checks). Servers are
  started and stopped only through `.factory/serve` (own process group per port,
  refuses a busy port, waits for readiness), so parallel reviewers never test or kill
  each other's server. A command that needs the app only while it runs (a shoot run, a
  Playwright flow, a discovery check) uses `.factory/serve-with --server "<cmd>" --port auto
  -- <command>` or `shoot --serve "<cmd>"`: it starts one or more servers, waits until each
  port answers, runs the command and always stops them again (process-group kill, also on a
  failure or Ctrl-C), with unique ports, names (`{name}`) and temporary dirs (`{tmp}`), so two
  jobs never share a container name or a database file (an app smoke job with fixed Docker
  container names and no cleanup once broke parallel runs).
- **Lean orchestrator prompt.** SKILL.md is re-read on every `/factory` turn, and those re-reads are
  the main token cost. It holds the core loop and every hard rule (37 KB, down from 66 KB in
  v0.15.0); rarely used commands (`rework`, `resume`, `drop`, `requeue`, `pause`, `sync`, `adopt`)
  and reference text (config keys, routing, layout, reviewer paths, bundle and triage rules,
  closing rules, auto-merge commands, resources) live in `commands/<name>.md`, each named by
  one "read `commands/<name>.md` first" line.
- **Silent failures.** `reviewer-code` checks the diff for errors that vanish instead of failing:
  swallowed exceptions, fallbacks that hide a failed lookup, unchecked exit codes, retries without
  a final error, `|| true` in scripts and CI, and untested error paths; each finding names
  `path:line` and the failure scenario. Our own checklist; the idea is credited in NOTICE.
- **Severity.** Findings are `[blocking]` or `[non-blocking]`; only blocking findings
  trigger another round. Non-blocking ones end up as Leftovers in `decision.md` (tracked as issues with `issues.leftover_issues`).
- **Everything in English.** Artifacts, reports and commit messages.

## Issues: triage, bundles and effort

With `config.issues` set, `/factory next` considers **every open issue** of `allowed_authors` unless it has a
label in `issues.skip_labels` (default `blocked`, `wontfix`, `factory:in-progress`); no `factory:ready` label is
needed (an old config that still has `issues.label` keeps requiring it; remove the key to take all). Steps:

1. `.factory/job triage prepare` filters mechanically: author, skip labels, issues that already have a job,
   an open PR/MR, a remote branch or a commit referencing them. The orchestrator fetches the issues with
   `gh issue list … --json …` or `glab issue list --per-page 100 --output json` (glab's `-F` is
   `--output-format` and prints a table); a file that is not JSON is refused with that command in the error.
   An issue whose job is still unfinished is continued, never started twice (`REUSED: <id>` from
   `job new --issue`/`triage bundle`).
2. The **factory-triage** agent (sonnet, medium, no Bash) is the *issue audit*: per issue the effort
   (`docs`: documentation only, no spec/reviewers/approver; `light`: small and local, code review only; `full`:
   everything else), issues it should skip (questions, epics, unclear), and which small related issues belong in
   one job.
3. `.factory/job triage plan` validates that plan: at most `limits.bundle_max` (default 4) issues in a
   `docs`/`light` job, `limits.full_bundle_max` (default 2, at most `bundle_max`) in a `full` job, `factory:docs|light|full` labels beat the agent, `factory:solo` is never
   bundled, issues the agent forgot become their own `full` job. You see the groups and agree (or `--yes`).
4. `triage start <k>` starts each group. A bundle is one job with `"issues": [..]`: one spec with criteria
   per issue, one PR with `Closes #a, Closes #b`, and all issues are closed after the merge.

### Bundle issues: your own grouping

To decide the grouping yourself, open a **bundle issue**: label it `factory:bundle` and list its members in its
description as a checklist, one per line, from the same project:

```markdown
Small export fixes, one job.

- [ ] #123
- [ ] #124
- [x] #125
```

Members also come from the forge where it has a native relation: **GitHub sub-issues** and **GitLab issue
links** (any link type, e.g. "relates to"; GitLab has no issue-under-issue children). `triage prepare` reads
them with `gh api`/`glab api`. Rules:

- Only a bundle issue by an `allowed_authors` login counts, and every member passes the same filter as any
  issue (open, allowed author, skip labels, no existing job/PR/commit). Closed members, members by other
  authors, issues of another project, nested bundles and `factory:solo` members are left out with a note.
- Members are not candidates on their own (`SKIPPED: #124: in bundle #120`); the bundle is **one job** with
  `"issues": [120, 123, 124]`, never split or mixed with other issues. The effort is the highest of the triage
  and the labels on the bundle and its members (the floor still applies); `bundle_max` only warns.
- `/factory issue 120` starts the bundle the same way (`triage bundle <mode> 120`).
- The spec has a section with acceptance criteria per member; the PR/MR body has `Closes #120`, `Closes #123`,
  `Closes #124` (your `issues.link` keyword), and `close_on_merge` closes the bundle and all members.

The effort has a **floor**: a `light` job whose diff touches CI/pipeline config, dependencies, containers,
schema/migrations or auth (or `delivery.auto_merge_never`) becomes `full` automatically; a `docs` job that touches
code continues as `light`.

**Effort labels.** Besides `factory:docs|light|full`, a label can mark an issue as small. By default
`easy` and `good first issue` (any case) set `light` with a **sonnet** builder (at the light builder's
`medium` effort). Before this, example-app #321 (`easy`) ran `full` with opus builders at
xhigh (the `full` builder defaulted to opus until then). A label sets the effort in both directions: `/factory issue <nr>` (default `full`) and a triage
plan that says `full` both yield `light` for an `easy` issue. Labels on one issue: the highest mode
wins, so `easy` + `factory:full` is `full`. The builder pin only holds while the job is `light` or
`docs`. The floor still applies: a diff that touches security/auth, schema, dependencies, CI or
`auto_merge_never` paths lifts the job to `full` and drops the pin. Configure it in `.factory/config.json`;
your table replaces the default, and `{}` switches it off:

```json
"effort": { "labels": { "easy": { "mode": "light", "builder": "sonnet" },
                        "good first issue": { "mode": "light", "builder": "sonnet" },
                        "docs-only": "docs" } }
```

## Status

The factory is in daily use: the `/factory` loop has run 40+ jobs in several repos (among
them example-app and example-service), from single features to triaged issue bundles,
with PR delivery, syncs and auto-merge. Feed findings back here.

**Releases.** A release is one commit whose subject ends in `(vX.Y.Z)`, with an annotated tag `vX.Y.Z` on
that commit. Push both at once: `git push origin main vX.Y.Z`. `install` records `git describe --tags` in
`.factory/VERSION`, so a release without its tag installs as the previous version (v0.14.2 did).
`tests/release_test.py` fails when a commit subject announces a version that has no tag containing it
(skipped for pull requests, where the tag comes later). CI on main stays red until the tag is pushed.

Every push and PR runs all suites in GitHub Actions (`.github/workflows/test.yml`). Locally:

| Suite | Checks | What |
|---|---|---|
| `bash tests/job_test.sh` | 1006 | the state machine in a throwaway repo with a bare remote, the agents played by writing their files: the full loop with CHANGES, REWORK and MERGE; budget, resume and sync limits (`limits.max_rounds`, `limits.max_resumes`, `limits.max_syncs`); the queue under six concurrent `new` calls; docs CLEAN/NOT-DOCS; superseded; `pr` delivery; rework after someone pushed; clean and resolved syncs; the auto-merge gate; reviewer selection by path; the full validation step, locally and on the forge's CI (fake `gh`/`glab`: pass, fail with log tails, pending, draft vs ready PR/MR, no pipeline); heavy priorities; metrics and `job report`; effort, routing, the security floor and the escalation ladder; house style; the `UI work:` line; light vs full ui/ux reviews; pause/unpause; requeue and queue order; syncs without a job slot (`job prs`); closing lines in pr-body.md and post-merge closing with a fake `glab`; reuse of a live job for the same issue; a raw.json that is a table; specialists by size and round; the worktree seed (hardlinks, the venv's paths, a differing lockfile); hidden acceptance tests; old job.json files; infra failures in CI (OOMKilled retried once, `VALIDATE: INFRA` without a rework round, a code failure never retried, GitLab `failure_reason`, `.factory/ci` on a `pr-open` MR); `job prs` for unfinished jobs with an MR (resume after an infra failure once the pipeline is green, a merged MR at `needs-human`); effort labels (`easy`, `good first issue`, `effort.labels`, the floor); `delivery.auto_merge_held` on and off; v0.17.0: the validation's PR/MR always a draft (`validate.draft: false` ignored, a ready one made a draft again, or `VALIDATE: ERROR` when that fails), `may-auto-merge`, the gate refusing a job before deliver/pr-open, a merge before the approver (`MERGED-UNAPPROVED`, the post-merge review filing its findings as issues, CLEAN closing the job's issues), a merge after an approver MERGE, `.factory/ci` running `job prs` on a merged MR, `ci wait` (success, failure, infra, timeout, an older head's pipeline, merged, unknown job), the preview cleanup before an infra retry (played and waited for, a slow cleanup, off without the key); v0.18.0: `docs.rules` (a rule hit without docs holds the job as `DOCS: missing update`, with its docs it passes, code outside every rule, `Docs: not needed` in build.md noted and quoted in the PR body, a waiver for another rule that does not count, the approver's waiver after the precheck, a broken rule ignored); v0.19.0: an approver's `ACCEPTED: audit row <n>` line (job 009's ⏭️ and ⚠️ rows: both accepted → auto-merge, one accepted, prose only, a ❌ row, the wrong row number), unverified reviews (`PASS (unverified: …)` goes on to validate, holds the precheck until `VERIFIED:`), the diff base when the local main lags origin/main after a sync (no CI hold, `Diff base:` in the prompts); input checks |
| `python3 -I tests/heavy_test.py` | 26 | `.factory/heavy`: the default slots and budget (max(2, cores − 1), the cores), env overrides, `--timeout` counting only the run (not the queue) and stopping a long command, the capped output of a long run (head 20, tail 150, the whole in the run log; `--tail`, `--full-output`, a redirected stdout untouched), exit 75 and a queued `heavy wait` saying they are no result |
| `python3 -I tests/guard_test.py` | 214 | allow/deny cases for `.factory/guard` (`tests/guard_cases.txt`), `serve-with` included |
| `python3 -I tests/watch_test.py` | 73 | the board, two repos, every key through a pseudo-terminal, `.factory/ci` with a fake `gh`; merged and closed MRs, a `merged-unapproved` job under NEEDS YOU |
| `python3 -I tests/forgecheck_test.py` | 35 | CI on drafts, on pushed branches and on PRs/MRs, the `validate` block, required checks, with a fake `gh`/`glab` |
| `python3 -I tests/ci_infra_test.py` | 29 | the infra classifier on recorded CI log snippets (OOMKilled after green tests, system failure, exit 137, registry push after green and after red tests, lint and test failures, a GitHub runner shutdown), per job and per pipeline; preview deploys with and without `ci.preview_cleanup_job` (example-service !123 timeout, a pre-upgrade hook, a Helm upgrade failure, `ci.preview_jobs`) |
| `python3 -I tests/release_test.py` | 5 | every `(vX.Y.Z)` in a commit subject has its tag (on a throwaway repo and on this one) |
| `python3 -I tests/install_test.py` | 22 | install, exclusion of every template skill, the skill's `commands/` files and `serve-with`, re-install, remove, a repo that tracks its own copy of a skill |
| `python3 -I tests/serve_with_test.py` | 22 | `.factory/serve-with`: two `http.server`s (a fixed free port and `auto`) fetched by one command, then both process groups and ports gone; the same after a failing command, a dying server, a busy port and SIGINT; two parallel runs with their own ports, names and temporary dirs; `shoot --serve` builds the serve-with call |
| `python3 -I tests/serve_test.py` | 1 | `serve status` lists only servers: a `heavy` ticket (`run/heavy-*.json`) beside them is skipped |
| `python3 -I tests/config_keys_test.py` | 54 | every config.json key the factory scripts read (`config()`, `load_config()`, `json.load` of config.json, through variables, parameters and helpers) is documented in README.md or `commands/config.md` |
| `python3 -I tests/prompts_test.py` | pass/fail | prompt copies and the contracts between prompts and scripts stay in step (verdict lines, effort pins, sections, vendored skills, NOTICE); SKILL.md at most 40 KB with a pointer line per `commands/` file, its hard rules and guard references, and every `.factory/` script and agent the skill names existing; the code reviewer's Silent failures checklist |

The guard was also checked in a real subagent run in a trusted project (`pytest` refused,
`echo` allowed, also in bypass mode).
