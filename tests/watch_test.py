"""Checks for .factory/watch: sections, width, CI summary, detail view, odd job.json files.

  python3 -I tests/watch_test.py

Builds a throwaway .factory/ with jobs in every section and a CI cache, then runs the
board the way a user would (no terminal, so no colours) and checks what it prints.
"""
import json, os, shutil, subprocess, sys, tempfile, time
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "template", ".factory")
fails, n = [], 0


def check(ok, msg):
    global n
    n += 1
    if not ok:
        fails.append(msg)


def at(minutes_ago):
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).strftime("%Y-%m-%dT%H:%M:%S%z")


def job(jid, stage, **kw):
    j = {"id": jid, "feature": f"feature of {jid}", "mode": "full", "stage": stage, "round": 1,
         "round_budget": 3, "history": [{"stage": "queued", "at": at(90)}, {"stage": stage, "at": at(30)}],
         "updated": at(5), "reviews": {}}
    j.update(kw)
    return j


tmp = tempfile.mkdtemp(prefix="factory-watch-test.")
try:
    fd = os.path.join(tmp, "my-repo", ".factory")
    os.makedirs(os.path.join(fd, "cache"))
    for f in ("watch", "heavy"):
        shutil.copy(os.path.join(SRC, f), fd)
    json.dump({"limits": {"active_jobs": 3, "open_prs": 5}, "delivery": {"mode": "pr"}},
              open(os.path.join(fd, "config.json"), "w"))
    jobs = [
        job("001-blocked-builder-with-a-very-long-name-that-must-be-cut", "needs-human",
            reason="builder blocked in round 1: needs the staging API key"),
        job("002-reviews-running", "review", review_sets={"1": ["code", "security", "audit"]},
            pending={"key": "review-1", "spawns": 2, "at": at(3)}),
        job("003-approving", "approve", precheck="ISSUES", pending={"key": "approve-1", "spawns": 1, "at": at(1)}),
        job("004-waiting", "queued", round=0),
        job("005-open-pr", "pr-open", pr_url="https://github.com/o/r/pull/77",
            history=[{"stage": "pr-open", "at": at(60 * 50)}, {"stage": "pr-open", "at": at(2), "event": "sync 1 pushed"}]),
        job("006-merged", "merged", updated=at(60)),
        job("007-superseded", "superseded", updated=at(60 * 24 * 30)),
        job("008-syncing", "pr-open", pr_url="https://gitlab.example/g/p/-/merge_requests/9",
            syncing={"n": 1}, pending={"key": "sync-1", "spawns": 1, "at": at(4)}),
        job("009-never-built", "needs-human", round=0, reason="Dropped by user: replaced by a bundle"),
    ]
    for j in jobs:
        os.makedirs(os.path.join(fd, "jobs", j["id"], "round-1"))
        json.dump(j, open(os.path.join(fd, "jobs", j["id"], "job.json"), "w"))
    open(os.path.join(fd, "jobs", "002-reviews-running", "round-1", "review-code.md"), "w").write("VERDICT: PASS\n")
    open(os.path.join(fd, "jobs", "002-reviews-running", "round-1", "review-security.md"), "w").write("VERDICT: CHANGES\n")
    open(os.path.join(fd, "jobs", "005-open-pr", "round-1", "build.md"), "w").write("BUILD: DONE\n")
    for bad, content in (("009-list", "[]"), ("010-broken", "{oops"), ("011-odd", json.dumps(
            {"stage": 5, "reviews": ["x"], "history": ["a"], "round": "x", "pending": "y"}))):
        os.makedirs(os.path.join(fd, "jobs", bad))
        open(os.path.join(fd, "jobs", bad, "job.json"), "w").write(content)
    json.dump({"pipeline": "failed", "merge": "dirty", "jobs": [
        {"name": "lint", "status": "success"}, {"name": "lint", "status": "failed"},
        {"name": "unit", "status": "success"}, {"name": "unit", "status": "success"}]},
        open(os.path.join(fd, "cache", "ci-005-open-pr.json"), "w"))
    json.dump({"pipelines": [{"branch": "main", "status": "success"}, {"branch": "main", "status": "failed"},
                             {"branch": "refs/merge-requests/12/train", "status": "success"},
                             {"branch": "feat/x", "status": "running"}]},
              open(os.path.join(fd, "cache", "ci-others.json"), "w"))

    env = dict(os.environ, COLUMNS="80", NO_COLOR="1", FACTORY_LOCK_DIR=os.path.join(tmp, "locks"),
               FACTORY_REPOS_FILE=os.path.join(tmp, "repos"))

    def watch(*args, fdir=fd):
        r = subprocess.run([sys.executable, "-I", os.path.join(fdir, "watch"), *args],
                           capture_output=True, text=True, env=env, timeout=60)
        check(r.returncode == 0 or "999" in args, f"watch {args} exit {r.returncode}: {r.stderr[-300:]}")
        return r.stdout

    # issue #19: a job nothing works on is marked as stalled; one that waits is not
    sd = os.path.join(tmp, "stall-repo", ".factory")
    os.makedirs(os.path.join(sd, "cache"))
    for f in ("watch", "heavy"):
        shutil.copy(os.path.join(SRC, f), sd)
    wt = os.path.join(tmp, "stall-wt")
    os.makedirs(wt)
    old = [{"stage": "review", "at": at(40)}]
    young = {"key": "spec", "spawns": 1, "at": at(20)}

    def stall_job(jid, stage, **kw):
        jdir = os.path.join(sd, "jobs", jid)
        os.makedirs(os.path.join(jdir, "round-1"))
        kw.setdefault("history", [{"stage": stage, "at": at(40)}])
        files = kw.pop("files", ())
        json.dump(job(jid, stage, **kw), open(os.path.join(jdir, "job.json"), "w"))
        for name in files:
            open(os.path.join(jdir, name), "w").write("VERDICT: PASS\n")
        for root, _, names in os.walk(jdir):
            for name in names:
                t = time.time() - 26 * 60
                os.utime(os.path.join(root, name), (t, t))

    reviewed = {"review_sets": {"1": ["code"]}, "files": ["round-1/review-code.md"]}
    stall_job("101-reviewed", "review", pending={"key": "review-1", "spawns": 1, "at": at(30)}, **reviewed)
    stall_job("102-spec-gone", "spec", pending={"key": "spec", "spawns": 1, "at": at(50)})
    stall_job("103-spec-running", "spec", pending=young)
    stall_job("104-queued", "queued")
    stall_job("105-human", "needs-human", reason="x")
    stall_job("106-heavy", "build", worktree=wt)
    stall_job("107-ci", "review", **reviewed)
    json.dump({"pipeline": "running"}, open(os.path.join(sd, "cache", "ci-107-ci.json"), "w"))

    stall_job("108-approved", "approve", pending={"key": "approve-1", "spawns": 1, "at": at(25)},
              files=["decision.md"])
    busy = os.path.join(tmp, "busy-wt")
    subprocess.run(["git", "init", "-q", busy], check=True)
    open(os.path.join(busy, "new.py"), "w").write("x = 1\n")   # a long build, still editing
    stall_job("109-long-build", "build", worktree=busy, pending={"key": "build-1", "spawns": 1, "at": at(50)})

    def stalled():
        rows = json.loads(watch("--json", "--no-ci", fdir=sd))
        return sorted(r["id"] for r in rows if r.get("stalled"))

    check(stalled() == ["101-reviewed", "102-spec-gone", "106-heavy", "108-approved"], f"stalled jobs: {stalled()}")
    fake = os.path.join(tmp, "x", ".factory", "heavy")   # any process run as .factory/heavy counts
    os.makedirs(os.path.dirname(fake))
    open(fake, "w").write("import time\ntime.sleep(60)\n")
    proc = subprocess.Popen([sys.executable, fake], cwd=wt)
    try:
        time.sleep(0.5)
        check(stalled() == ["101-reviewed", "102-spec-gone", "108-approved"], f"with a heavy command: {stalled()}")
    finally:
        proc.kill()
        proc.wait()
    open(os.path.join(os.path.dirname(fake), "ci"), "w").write("import time\ntime.sleep(60)\n")
    proc = subprocess.Popen([sys.executable, os.path.join(os.path.dirname(fake), "ci"), "wait", "101"], cwd=tmp)
    try:
        time.sleep(0.5)
        check("101-reviewed" not in stalled(), "`ci wait <number>` not seen")
    finally:
        proc.kill()
        proc.wait()
    for flags in (("--once",), ("--once", "--compact")):
        text = watch(*flags, fdir=sd)
        check("STALLED: 101 in review for 26m" in text, f"no stalled line {flags}: {text}")
        check("STALLED: 103" not in text, "a running agent is marked stalled")
    json.dump({"limits": {"stall_after_min": 60}}, open(os.path.join(sd, "config.json"), "w"))
    check(stalled() == [], f"stall_after_min: {stalled()}")

    out = watch("--once")
    if os.environ.get("SHOW"):
        print(out)
    lines = out.splitlines()
    check(all(len(l) <= 80 for l in lines), "a line is wider than 80: " + repr(max(lines, key=len)))
    titles = [l.split(" (")[0] for l in lines if l.split(" (")[0] in ("NEEDS YOU", "RUNNING", "QUEUED", "OPEN PRs", "UNKNOWN STAGE")]
    check(titles == ["NEEDS YOU", "RUNNING", "QUEUED", "OPEN PRs", "UNKNOWN STAGE"], f"section order {titles}")
    check("builder blocked in round 1: needs the staging API key" in out, "needs-human reason not shown in full")
    check("→ /factory approve 001-blocked" in out, "next command for needs-human missing")
    check("→ /factory drop 009-never-built" in out and "approve 009" not in out,
          "a needs-human job that was never built (round 0) should offer drop, not approve")
    check("blocked-builder-with" in out and "…" in out, "long job name not cut with an ellipsis")
    check("reviews 2/3 ✓✗ · waiting audit (resume 1)" in out, "review progress missing")
    check("approver (opus)" in out, "opus approver after ISSUES not shown")
    check("sync 1: sync builder" in out, "running sync not shown under RUNNING")
    check("waits for a slot" in out, "queued line missing")
    check("005 open-pr" in out and "· 2d" in out.split("005 open-pr")[1].split("\n")[0],
          "PR age not counted from when it was first opened")
    check("#77  ✗ lint  ·  conflict → sync" in out, "PR line: failing check by name and merge state")
    check("unit" not in out, "passing checks are named instead of counted")
    check("DONE  1 merged · 1 superseded · 1 this week" in out and "006" not in out, "DONE line wrong or finished jobs listed")
    check("other CI  main ✓  feat/x ●" in out, "other CI: one cell per branch, latest status")
    check("factory · my-repo" in lines[0] and "active 3/3" in lines[0] and "PRs 1/5" in lines[0], "header wrong: " + lines[0])
    check("011 odd" in out, "odd job.json not shown as unknown stage")

    out = watch("--once", "--compact")
    check(len([l for l in out.splitlines() if l.startswith(" ")]) <= 9, "--compact is not one line per job")
    out = watch("--once", "--all")
    check("006 merged" in out and "007 superseded" in out, "--all does not list finished jobs")
    out = watch("--once", "--no-ci")
    check("lint" not in out and "other CI" not in out, "--no-ci still shows CI")

    # Adoptable PRs/MRs (merge conflict, no job), as `.factory/job adoptable` cached them; an adopted one drops off
    json.dump({"prs": [{"nr": 700, "branch": "feat/700-x", "title": "x"}, {"nr": 701, "branch": "feat/701-y", "title": "y"}]},
              open(os.path.join(fd, "cache", "adoptable.json"), "w"))
    aj = job("012-adopted", "pr-open", mode="adopted", adopted=True, pr_number=701, round=0,
             pr_url="https://github.com/o/r/pull/701", branch="feat/701-y")
    os.makedirs(os.path.join(fd, "jobs", aj["id"]))
    json.dump(aj, open(os.path.join(fd, "jobs", aj["id"], "job.json"), "w"))
    out = watch("--once", "--no-ci")
    check("adoptable (merge conflict, no job)" in out and "#700 feat/700-x → /factory adopt 700" in out,
          "adoptable PR not on the board")
    check("adopt 701" not in out, "an adopted PR is still listed as adoptable")
    nxt = {d["id"]: d["next"] for d in json.loads(watch("--json", "--no-ci"))}
    check(nxt.get("012-adopted") is None, f"an adopted PR without a conflict offers {nxt.get('012-adopted')}")
    shutil.rmtree(os.path.join(fd, "jobs", aj["id"]))
    os.remove(os.path.join(fd, "cache", "adoptable.json"))

    # `.factory/job pause`: the header says the queue starts nothing
    json.dump({"at": "2026-11-20T10:00:00+0000", "reason": "finish running jobs"}, open(os.path.join(fd, "paused"), "w"))
    head = watch("--once", "--no-ci").splitlines()[0]
    check("factory · my-repo  PAUSED" in head and len(head) <= 80, "paused repo not flagged in the header: " + head)
    os.remove(os.path.join(fd, "paused"))
    check("PAUSED" not in watch("--once", "--no-ci").splitlines()[0], "PAUSED shown after unpause")

    # A GitLab MR that is no longer open (merged or closed) while the job still says pr-open
    json.dump({"pipeline": "success", "merge": "not_open", "jobs": [{"name": "t", "status": "success"}]},
              open(os.path.join(fd, "cache", "ci-005-open-pr.json"), "w"))
    out = watch("--once")
    check("no longer open → /factory status" in out, "a merged/closed MR is not flagged as stale")
    check("refs/merge-requests" not in out, "GitLab merge-request refs shown under other CI")
    nxt = {d["id"]: d["next"] for d in json.loads(watch("--json"))}
    check(nxt.get("005-open-pr") == "/factory status", f"next for a no-longer-open MR: {nxt.get('005-open-pr')}")
    # merged on the forge: `job prs` (through /factory status or .factory/ci) marks it merged, never a sync
    json.dump({"pipeline": "success", "merge": "merged", "mr_state": "merged", "jobs": [{"name": "t", "status": "success"}]},
              open(os.path.join(fd, "cache", "ci-005-open-pr.json"), "w"))
    out = watch("--once")
    check("merged on the forge → /factory status" in out and "→ sync" not in out, "a merged MR shown as needing a sync")
    json.dump({"pipeline": "success", "merge": "closed", "mr_state": "closed", "jobs": []},
              open(os.path.join(fd, "cache", "ci-005-open-pr.json"), "w"))
    check("closed without merge → human" in watch("--once"), "a closed MR is not flagged for the human")
    # merged before the approver (v0.17.0): NEEDS YOU, with the post-merge review as the next step
    mu = os.path.join(fd, "jobs", "012-merged-unapproved")
    os.makedirs(mu)
    json.dump(job("012-merged-unapproved", "merged-unapproved", pr_url="https://gitlab.example/g/p/-/merge_requests/711",
                  reason="merged on the forge at review, before the approver ran"), open(os.path.join(mu, "job.json"), "w"))
    board = json.loads(watch("--json"))
    row = next((d for d in board if d["id"] == "012-merged-unapproved"), {})
    check(row.get("section") == "needs" and row.get("next") == "/factory resume 012-merged-unapproved",
          f"merged-unapproved not under NEEDS YOU with /factory resume: {row}")
    check("merged-unapproved' is not one" not in watch("--once"), "merged-unapproved shown as an unknown stage")
    shutil.rmtree(mu)
    json.dump({"pipeline": "failed", "merge": "dirty", "jobs": [
        {"name": "lint", "status": "success"}, {"name": "lint", "status": "failed"},
        {"name": "unit", "status": "success"}, {"name": "unit", "status": "success"}]},
        open(os.path.join(fd, "cache", "ci-005-open-pr.json"), "w"))

    data = json.loads(watch("--json"))
    sec = {d["id"]: d["section"] for d in data}
    check(sec.get("001-blocked-builder-with-a-very-long-name-that-must-be-cut") == "needs"
          and sec.get("008-syncing") == "running" and sec.get("006-merged") == "done"
          and sec.get("005-open-pr") == "prs", f"--json sections {sec}")
    check(next(d for d in data if d["id"] == "005-open-pr")["next"] == "/factory sync 005-open-pr",
          "--json next command for a conflicting PR")

    out = watch("002")
    check("002-reviews-running · my-repo · full · review · round 1/3" in out, "detail header wrong")
    check("timeline" in out and "← now" in out and "next     /factory resume 002" in out, "detail timeline/next missing")
    check("reviews" in out and "code" in out and "security" in out, "detail review matrix missing")
    out = watch("005")
    check("BUILD: DONE" in out and "failed   lint" in out and "passed   1 checks" in out, "detail files/CI wrong")
    check("no job" in watch("999"), "unknown job id not reported")

    # A heavy slot held in a job's worktree: the board shows its weight and priority
    import fcntl
    wt2 = os.path.join(tmp, "wt-002")
    os.makedirs(wt2)
    jp = os.path.join(fd, "jobs", "002-reviews-running", "job.json")
    j2 = json.load(open(jp)); j2["worktree"] = wt2; json.dump(j2, open(jp, "w"))
    os.makedirs(env["FACTORY_LOCK_DIR"], exist_ok=True)
    slot = open(os.path.join(env["FACTORY_LOCK_DIR"], "slot-0.lock"), "a+")
    fcntl.flock(slot, fcntl.LOCK_EX | fcntl.LOCK_NB)
    slot.seek(0); slot.truncate()
    json.dump({"pid": os.getpid(), "cwd": wt2, "cmd": "pytest -q tests/test_a.py", "weight": 1,
               "priority": "high", "since": time.time() - 30}, slot)
    slot.flush()
    out = watch("--once")
    check("pytest -q tests/test_a.py · 1 cores · high ·" in out, "heavy line without the priority")
    check("high priority" in watch("002"), "detail heavy line without the priority")
    slot.close()

    # A second repo, both registered: --repos shows them together, with the repo in each card
    fd2 = os.path.join(tmp, "other-repo", ".factory")
    os.makedirs(os.path.join(fd2, "jobs", "001-elsewhere"))
    json.dump(job("001-elsewhere", "needs-human", reason="approver escalated"),
              open(os.path.join(fd2, "jobs", "001-elsewhere", "job.json"), "w"))
    open(env["FACTORY_REPOS_FILE"], "w").write(f"{os.path.dirname(fd)}\n{os.path.dirname(fd2)}\n/nonexistent\n")
    out = watch("--once", "--repos")
    check("factory · 2 repos" in out and "other-repo/001 elsewhere" in out and "my-repo/001 blocked" in out,
          "--repos does not show both repos with their names")
    check(out.index("NEEDS YOU (3)") < out.index("RUNNING"), "--repos does not merge sections across repos")

    # The interactive board: every key, wide and narrow, through a pseudo-terminal
    import pty, fcntl, termios, struct, select
    for cols in (80, 160):
        pid, master = pty.fork()
        if pid == 0:
            os.environ.update(env, TERM="xterm-256color")
            os.environ.pop("NO_COLOR", None)
            os.execv(sys.executable, [sys.executable, "-I", os.path.join(fd, "watch"), "--no-ci"])
        fcntl.ioctl(master, termios.TIOCSWINSZ, struct.pack("HHHH", 40, cols, 0, 0))
        screen = b""

        def drain(t=0.4):
            global screen
            end = time.time() + t
            while time.time() < end:
                r, _, _ = select.select([master], [], [], 0.05)
                if r:
                    try:
                        screen += os.read(master, 65536)
                    except OSError:
                        return

        drain(1.5)
        for k in ["j", "j", "k", "l", "h", "\r", "j", "\x1b", "a", "v", "v", "/", "open", "\r", "c", "\x1b",
                  "?", "x", "R", "r", "\x1b[B", "\x1b[A", "\r", "\x1b"]:
            os.write(master, k.encode())
            drain(0.25)
        os.write(master, b"q")
        drain(1)
        _, status = os.waitpid(pid, 0)
        os.close(master)
        text = screen.decode(errors="replace")
        check(os.WEXITSTATUS(status) == 0 and "Traceback" not in text, f"TUI at {cols} columns: exit {status}, "
              + (text[text.find('Traceback'):][:400] if "Traceback" in text else ""))
        check("NEEDS YOU" in text and "001" in text, f"TUI at {cols} columns shows no board")
        check("copied:" in text or "copy this:" in text or "nothing to copy" in text, f"TUI at {cols}: c gave no message")

    # .factory/ci with a fake `gh`: a PR that merged on the forge reports merge=merged, not
    # the UNKNOWN that mergeStateStatus is for a PR that is no longer open
    cd = os.path.join(tmp, "ci-repo", ".factory")
    os.makedirs(os.path.join(cd, "cache"))
    os.makedirs(os.path.join(tmp, "bin"))
    shutil.copy(os.path.join(SRC, "ci"), cd)
    json.dump({"forge": "github"}, open(os.path.join(cd, "config.json"), "w"))
    for jid in ("003-open",):
        jdir = os.path.join(cd, "jobs", jid)
        os.makedirs(jdir)
        json.dump(job(jid, "pr-open", pr_url="https://github.com/o/r/pull/" + str(len(jid)), branch="factory/" + jid),
                  open(os.path.join(jdir, "job.json"), "w"))
    gh = os.path.join(tmp, "bin", "gh")
    open(gh, "w").write("#!/bin/sh\n[ \"$1\" = run ] && { echo '[]'; exit 0; }\n"
                        "echo '{\"number\":1,\"state\":\"'$GH_STATE'\",\"mergeStateStatus\":\"'$GH_MERGE'\",\"statusCheckRollup\":[]}'\n")
    os.chmod(gh, 0o755)
    for state, merge, want in (("MERGED", "UNKNOWN", "merged"), ("CLOSED", "UNKNOWN", "closed"), ("OPEN", "CLEAN", "clean")):
        env = dict(os.environ, PATH=os.path.join(tmp, "bin") + os.pathsep + os.environ["PATH"],
                   GH_STATE=state, GH_MERGE=merge)
        subprocess.run([sys.executable, "-I", os.path.join(cd, "ci"), "--once", "--ttl", "0", "--quiet", "003-open"],
                       env=env, capture_output=True, text=True, cwd=tmp)
        c = json.load(open(os.path.join(cd, "cache", "ci-003-open.json")))
        check(c.get("merge") == want, f"ci: PR {state} (mergeStateStatus {merge}) gives merge={c.get('merge')}, want {want}")
finally:
    if os.environ.get("KEEP"):
        print("kept", tmp)
    else:
        shutil.rmtree(tmp, ignore_errors=True)

for f in fails:
    print("FAIL", f)
print(f"watch_test: {n - len(fails)}/{n} ok")
sys.exit(1 if fails else 0)
